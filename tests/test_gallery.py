import hashlib
import io
import os
import shutil
import tarfile
import tempfile
import unittest
from base64 import b64encode
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from starlette.testclient import TestClient

from app import SERVER_INSTRUCTIONS, SKILL_ROOT, SKILL_URI, create_app

URL = "http://127.0.0.1:8000"
TOKEN = "local-test-token-not-for-deployment"
AUTH = ("camille", "test-password")


class GalleryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "data"
        settings = patch.dict(os.environ, {
            "GALLERY_URL": URL, "GALLERY_DATA": str(self.data),
            "GALLERY_USER": AUTH[0], "GALLERY_PASSWORD": AUTH[1], "MCP_TOKEN": TOKEN,
        })
        settings.start()
        self.addCleanup(settings.stop)
        self.client = self.enterContext(TestClient(create_app(), base_url=URL))

    def upload(self, title, image_format="PNG", **metadata):
        buffer = io.BytesIO()
        mode = "RGBA" if image_format == "PNG" else "RGB"
        Image.new(mode, (12, 10)).save(buffer, image_format)
        data = buffer.getvalue()
        response = self.client.post("/api/images", auth=AUTH, headers={
            "Origin": URL, "X-Gallery-Import": "1",
        }, data={"title": title, "kind": "illustration", **metadata},
            files={"image": ("visuel", data)})
        return response, data

    def test_import_search_download_and_restore(self):
        flat, _ = self.upload("Loupe", "WEBP", style="flat")
        paper, png = self.upload("Dauphin découpé", tags="animaux, océan", style="papier", subject="mer")
        capture, _ = self.upload("Tableau de bord", "JPEG", kind="capture")
        self.assertEqual([r.status_code for r in (flat, paper, capture)], [201, 201, 201])
        item = paper.json()["image"]
        duplicate, _ = self.upload("Autre titre")
        self.assertFalse(duplicate.json()["created"])
        self.assertEqual(duplicate.json()["image"], item)
        result = self.client.get("/api/images", auth=AUTH, params={
            "query": "decoupe", "tags": "ocean", "style": "papier",
            "subject": "mer", "format": "png", "kind": "illustration",
        })
        self.assertEqual(result.json()["images"], [item])
        self.assertEqual(self.client.get(item["url"]).status_code, 401)
        original = self.client.get(item["url"] + "?download", auth=AUTH)
        self.assertIn("attachment", original.headers["content-disposition"])
        self.assertEqual(original.content, png)
        self.assertEqual(Image.open(io.BytesIO(original.content)).getextrema()[-1], (0, 0))
        preview = self.client.get(item["thumbnail_url"], auth=AUTH)
        self.assertEqual(preview.headers["content-type"], "image/webp")

        archive = shutil.make_archive(str(self.root / "copy"), "gztar", self.root, "data")
        restored = self.root / "restored"
        with tarfile.open(archive) as backup:
            backup.extractall(restored, filter="data")
        with patch.dict(os.environ, {"GALLERY_DATA": str(restored / "data")}):
            with TestClient(create_app(), base_url=URL) as client:
                self.assertEqual(len(client.get("/api/images", auth=AUTH).json()["images"]), 3)
                self.assertEqual(client.get(item["url"], auth=AUTH).content, png)
                self.assertEqual(client.get(item["thumbnail_url"], auth=AUTH).content, preview.content)

    def rpc(self, method, params=None, *, version=None):
        headers = {"Accept": "application/json, text/event-stream"}
        if version:
            headers["MCP-Protocol-Version"] = version
        response = self.client.post(f"/mcp/{TOKEN}", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {},
        })
        return response.json()

    def test_mcp_manifest_and_rejection(self):
        wrong = self.client.post("/mcp/faux", json={})
        self.assertEqual(wrong.status_code, 404)
        self.assertEqual(self.client.get("/").status_code, 401)
        self.assertEqual(self.client.post("/api/images", auth=AUTH).status_code, 403)
        initialized = self.rpc("initialize", {
            "protocolVersion": "2025-11-25",
            "clientInfo": {"name": "gallery-test", "version": "1"},
            "capabilities": {"extensions": {"io.modelcontextprotocol/skills": {}}},
        })
        capabilities = initialized["result"]["capabilities"]
        self.assertEqual(initialized["result"]["instructions"], SERVER_INSTRUCTIONS)
        self.assertIn("io.modelcontextprotocol/skills", capabilities["extensions"])
        self.assertIn("resources", capabilities)
        version = initialized["result"]["protocolVersion"]
        listing = self.rpc("skills/list", version=version)["result"]["skills"]
        self.assertEqual(listing[0]["uri"], SKILL_URI)
        entry = self.rpc("skills/get", {"uri": SKILL_URI}, version=version)["result"]["skill"]
        self.assertEqual(entry, listing[0])
        self.assertEqual(
            [resource["uri"] for resource in entry["resources"]],
            [
                SKILL_URI,
                "skill://slide-image/agents/openai.yaml",
                "skill://slide-image/assets/icon.svg",
            ],
        )
        unknown = self.rpc("skills/get", {"uri": "skill://unknown/SKILL.md"}, version=version)
        self.assertEqual(unknown["error"]["code"], -32602)
        for manifest in entry["resources"]:
            file = self.rpc("resources/read", {"uri": manifest["uri"]}, version=version)["result"]["contents"][0]
            content = file["text"].encode()
            self.assertEqual(manifest["digest"], "sha256:" + hashlib.sha256(content).hexdigest())
            self.assertEqual(manifest["size"], len(content))
        interface = self.rpc("resources/read", {
            "uri": "skill://slide-image/agents/openai.yaml",
        }, version=version)["result"]["contents"][0]["text"]
        self.assertIn('default_prompt: "Utilise $slide-image', interface)
        self.assertIn("si la bibliothèque n’en contient aucun", interface)

        rules = self.rpc("tools/call", {"name": "get_image_rules", "arguments": {}}, version=version)
        skill_text = self.rpc("resources/read", {"uri": SKILL_URI}, version=version)["result"]["contents"][0]["text"]
        self.assertEqual(rules["result"]["content"][0]["text"], skill_text)
        for expected in (
            "rechercher d’abord l’image demandée ou un équivalent pertinent",
            "Si elle ne retourne aucun résultat pertinent",
            "Une action explicitement demandée reste prioritaire",
            "demande explicitement de créer sans publier",
            "Pour une recherche seule",
            "sans produire ni importer de visuel de substitution",
        ):
            self.assertIn(expected, skill_text)
        self.assertIn("si aucun résultat pertinent n'est trouvé", SERVER_INSTRUCTIONS)

    def test_standard_mcp_search(self):
        self.upload("Loupe")
        tools = self.rpc("tools/list")["result"]["tools"]
        names = [tool["name"] for tool in tools]
        self.assertEqual(names, [
            "get_image_rules", "search_images", "list_images", "upload_image", "import_image", "get_image",
            "update_image", "delete_image",
        ])
        rules = next(tool for tool in tools if tool["name"] == "get_image_rules")
        self.assertTrue(rules["annotations"]["readOnlyHint"])
        self.assertFalse(rules["annotations"]["openWorldHint"])
        upload = next(tool for tool in tools if tool["name"] == "upload_image")
        self.assertEqual(upload["_meta"]["openai/fileParams"], ["image"])
        self.assertEqual(upload["inputSchema"]["properties"]["image"]["$ref"], "#/$defs/OpenAIFile")
        self.assertIn("véritable fichier produit", upload["description"])
        for name in ("get_image_rules", "search_images", "list_images", "get_image"):
            reading = next(tool for tool in tools if tool["name"] == name)
            self.assertTrue(reading["annotations"]["readOnlyHint"])
            self.assertFalse(reading["annotations"]["openWorldHint"])
        deletion = next(tool for tool in tools if tool["name"] == "delete_image")
        self.assertTrue(deletion["annotations"]["destructiveHint"])
        self.assertFalse(deletion["annotations"]["readOnlyHint"])
        for query, expected in (("loupe", 1), ("introuvable", 0)):
            response = self.rpc("tools/call", {"name": "search_images", "arguments": {"query": query}})
            self.assertEqual(len(response["result"]["structuredContent"]["images"]), expected)
        listed = self.rpc("tools/call", {"name": "list_images", "arguments": {}})
        self.assertEqual([image["title"] for image in listed["result"]["structuredContent"]["images"]], ["Loupe"])
        rules_result = self.rpc("tools/call", {"name": "get_image_rules", "arguments": {}})
        self.assertEqual(
            rules_result["result"]["content"][0]["text"],
            SKILL_ROOT.joinpath("SKILL.md").read_bytes().decode("utf-8"),
        )
        invalid_rules = self.rpc("tools/call", {"name": "get_image_rules", "arguments": "invalid"})
        self.assertEqual(invalid_rules["error"]["code"], -32602)

    def test_mcp_upload_from_chatgpt_file(self):
        buffer = io.BytesIO()
        Image.new("RGB", (18, 14), (80, 120, 200)).save(buffer, "JPEG")
        with patch("app.download_image", return_value=buffer.getvalue()) as download:
            uploaded = self.rpc("tools/call", {"name": "upload_image", "arguments": {
                "image": {
                    "download_url": "https://files.openai.example/temporary-image",
                    "file_id": "file_123", "mime_type": "image/jpeg", "file_name": "bleu.jpg",
                },
                "title": "Rectangle bleu", "tags": ["bleu"], "kind": "illustration",
            }})["result"]["structuredContent"]
        download.assert_called_once_with("https://files.openai.example/temporary-image")
        self.assertTrue(uploaded["created"])
        self.assertEqual(uploaded["file_id"], "file_123")
        self.assertEqual(uploaded["image"]["format"], "jpg")

    def test_mcp_import_get_and_update(self):
        buffer = io.BytesIO()
        Image.new("RGBA", (20, 16), (230, 160, 170, 255)).save(buffer, "PNG")
        encoded = b64encode(buffer.getvalue()).decode()
        imported = self.rpc("tools/call", {"name": "import_image", "arguments": {
            "image_base64": "data:image/png;base64," + encoded,
            "title": "Tirelire rose", "tags": ["argent", "cochon"],
            "style": "papier découpé", "subject": "épargne",
        }})["result"]["structuredContent"]
        self.assertTrue(imported["created"])
        image_id = imported["image"]["id"]

        fetched = self.rpc("tools/call", {"name": "get_image", "arguments": {
            "image_id": image_id,
        }})["result"]
        self.assertEqual(fetched["content"][1]["type"], "image")
        self.assertEqual(fetched["content"][1]["mimeType"], "image/png")
        self.assertEqual(fetched["content"][1]["data"], encoded)
        fetched = fetched["structuredContent"]["image"]
        self.assertEqual(fetched["title"], "Tirelire rose")
        self.assertEqual(fetched["tags"], ["argent", "cochon"])

        updated = self.rpc("tools/call", {"name": "update_image", "arguments": {
            "image_id": image_id, "title": "Tirelire cochon rose",
            "tags": ["budget", "épargne"], "course": "Finances",
        }})["result"]["structuredContent"]["image"]
        self.assertEqual(updated["id"], image_id)
        self.assertEqual(updated["title"], "Tirelire cochon rose")
        self.assertEqual(updated["tags"], ["budget", "épargne"])
        self.assertEqual(updated["style"], "papier découpé")
        self.assertEqual(updated["course"], "Finances")
        self.assertEqual(self.client.get(updated["url"], auth=AUTH).content, buffer.getvalue())

        duplicate = self.rpc("tools/call", {"name": "import_image", "arguments": {
            "image_base64": encoded, "title": "Titre ignoré",
        }})["result"]["structuredContent"]
        self.assertFalse(duplicate["created"])
        self.assertEqual(duplicate["image"]["title"], "Tirelire cochon rose")

        deleted = self.rpc("tools/call", {"name": "delete_image", "arguments": {
            "image_id": image_id,
        }})["result"]["structuredContent"]["deleted_image"]
        self.assertEqual(deleted["id"], image_id)
        self.assertEqual(self.client.get(updated["url"], auth=AUTH).status_code, 404)
        self.assertEqual(self.client.get(updated["thumbnail_url"], auth=AUTH).status_code, 404)
        self.assertEqual(self.client.get("/api/images", auth=AUTH).json()["images"], [])
        self.assertFalse((self.data / "images" / f"{image_id}.png").exists())
        self.assertFalse((self.data / "images" / f"{image_id}.thumb.webp").exists())

        unknown_delete = self.rpc("tools/call", {"name": "delete_image", "arguments": {
            "image_id": image_id,
        }})["error"]
        self.assertEqual(unknown_delete["code"], -32602)

    def test_mcp_image_tools_reject_invalid_input(self):
        invalid_upload = self.rpc("tools/call", {"name": "upload_image", "arguments": {
            "image": {"download_url": "", "file_id": "file_123"}, "title": "Invalide",
        }})["error"]
        self.assertEqual(invalid_upload["code"], -32602)
        invalid_import = self.rpc("tools/call", {"name": "import_image", "arguments": {
            "image_base64": "pas du base64", "title": "Invalide",
        }})["error"]
        self.assertEqual(invalid_import["code"], -32602)
        unknown = self.rpc("tools/call", {"name": "get_image", "arguments": {
            "image_id": "0" * 64,
        }})["error"]
        self.assertEqual(unknown["code"], -32602)
