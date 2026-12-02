import hashlib
import json
import os
import re
import secrets
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import yaml
from PIL import Image
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.resources import BinaryResource, TextResource
from mcp.server.skills import Skills
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from mcp.shared.skills import GetSkillResult, ListSkillsResult, Skill, SkillResource
from mcp.types import INVALID_PARAMS, CallToolResult, ImageContent, TextContent, ToolAnnotations
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from gallery import MAX_IMAGE, Gallery

ROOT = Path(__file__).resolve().parent
SKILL_ROOT = ROOT / "SKILLS/slide-image"
SKILL_URI = "skill://slide-image/SKILL.md"
SKILL_MIME_TYPES = {
    ".md": "text/markdown", ".yaml": "application/yaml", ".yml": "application/yaml",
    ".svg": "image/svg+xml", ".json": "application/json", ".txt": "text/plain",
}
IMAGE_PATH = re.compile(r"[0-9a-f]{64}\.(?:png|jpg|webp|thumb\.webp)")
IMAGE_ID = re.compile(r"[0-9a-f]{64}")
DATA_URI = re.compile(r"data:image/(?:png|jpeg|webp);base64,", re.IGNORECASE)
MAX_BASE64 = ((MAX_IMAGE + 2) // 3) * 4
MIME_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
SERVER_INSTRUCTIONS = """Workflow de création et de publication des illustrations :

- Si la demande ne précise aucune action, rechercher d'abord l'image demandée ou un équivalent pertinent avec search_images. Utiliser le meilleur résultat pertinent sans générer ; si aucun résultat pertinent n'est trouvé, générer l'illustration puis la publier dans la galerie.
- Une action explicitement demandée reste prioritaire. Une recherche seule ne déclenche pas de génération. Toute demande explicite de création ou de retouche déclenche une génération suivie d'une publication dans la galerie.
- Avant de générer, appeler get_image_rules et appliquer intégralement les règles retournées.
- Utiliser exclusivement le générateur natif d'images du client. Ne jamais le remplacer par du SVG, Python, JavaScript, Canvas ou une image trouvée sur Internet.
- Après la génération, transmettre le véritable fichier produit à upload_image avec un titre, une description, des tags, le style, le sujet et la source. Utiliser import_image uniquement si le paramètre fichier est indisponible mais que les données binaires sont accessibles.
- Vérifier le succès de la publication et retourner l'URL de l'image hébergée. Ne pas demander de validation intermédiaire, sauf demande explicite de l'utilisateur.
- Si l'utilisateur demande explicitement de ne pas publier, s'arrêter après la génération.
- Si la génération ou le transfert échoue, signaler le blocage sans créer de visuel de substitution.

Le serveur fournit les règles et la galerie, mais le générateur natif et la remise de son fichier dépendent des capacités disponibles dans le client.
"""


class OpenAIFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    download_url: str
    file_id: str
    mime_type: str = ""
    file_name: str = ""


def download_image(url):
    """Télécharger un fichier temporaire fourni par le client MCP, avec une taille bornée."""
    location = urlsplit(url)
    if (
        location.scheme not in {"https", "http"} or not location.hostname
        or location.username or location.password
        or (location.scheme == "http" and location.hostname not in {"localhost", "127.0.0.1"})
    ):
        raise ValueError("L’URL de téléchargement du fichier est invalide.")
    request = Request(url, headers={"User-Agent": "slides-images/1.0"})
    with urlopen(request, timeout=30) as response:
        final = urlsplit(response.geturl())
        if (
            final.scheme not in {"https", "http"} or not final.hostname
            or final.username or final.password
            or (final.scheme == "http" and final.hostname not in {"localhost", "127.0.0.1"})
        ):
            raise ValueError("La redirection du fichier est invalide.")
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_IMAGE:
            raise ValueError("Le fichier dépasse 12 Mio.")
        data = response.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise ValueError("Le fichier dépasse 12 Mio.")
    return data


def load_skill():
    """Charger un skill SEP-2640 complet et figer son manifeste au démarrage."""
    files = {}
    paths = [path for path in SKILL_ROOT.rglob("*") if path.is_file()]
    paths.sort(key=lambda path: (
        path.relative_to(SKILL_ROOT).as_posix() != "SKILL.md",
        path.relative_to(SKILL_ROOT).as_posix(),
    ))
    for path in paths:
        files[path.relative_to(SKILL_ROOT).as_posix()] = path.read_bytes()
    if "SKILL.md" not in files:
        raise ValueError("Le skill slide-image doit contenir SKILL.md.")
    skill_text = files["SKILL.md"].decode()
    sections = skill_text.split("---", 2)
    if len(sections) != 3 or sections[0].strip():
        raise ValueError("Le frontmatter de SKILL.md est invalide.")
    frontmatter = yaml.safe_load(sections[1])
    if not isinstance(frontmatter, dict):
        raise ValueError("Le frontmatter de SKILL.md doit être un objet YAML.")

    manifest = []
    served = []
    for relative, content in files.items():
        uri = f"skill://slide-image/{relative}"
        mime_type = SKILL_MIME_TYPES.get(Path(relative).suffix.lower(), "application/octet-stream")
        manifest.append(SkillResource(
            uri=uri, digest=f"sha256:{hashlib.sha256(content).hexdigest()}", size=len(content),
        ))
        try:
            text = content.decode()
        except UnicodeDecodeError:
            served.append(BinaryResource(uri=uri, name=relative, mime_type=mime_type, data=content))
        else:
            served.append(TextResource(uri=uri, name=relative, mime_type=mime_type, text=text))
    return Skill(uri=SKILL_URI, frontmatter=frontmatter, resources=manifest), served


def create_app():
    public_url = os.environ["GALLERY_URL"].rstrip("/")
    authority = urlsplit(public_url)
    if authority.scheme not in {"https", "http"} or not authority.hostname or authority.path or authority.query or authority.fragment or authority.username:
        raise ValueError("GALLERY_URL doit être une origine HTTP(S).")
    if authority.scheme == "http" and authority.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("HTTPS est requis hors localhost.")
    token = os.environ["MCP_TOKEN"]
    password = os.environ["GALLERY_PASSWORD"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,}", token) or not password:
        raise ValueError("Configurer un jeton MCP aléatoire et un mot de passe.")
    basic = b"Basic " + b64encode(f"{os.getenv('GALLERY_USER', 'camille')}:{password}".encode())
    gallery = Gallery(os.environ["GALLERY_DATA"], public_url)
    entry, skill_resources = load_skill()

    async def list_skills(context, params):
        return ListSkillsResult(skills=[entry])

    async def get_skill(context, params):
        if str(params.uri) != SKILL_URI:
            raise MCPError(code=INVALID_PARAMS, message="Skill inconnu.")
        return GetSkillResult(skill=entry)

    mcp = MCPServer(
        "Visuels pour les slides", instructions=SERVER_INSTRUCTIONS,
        extensions=[Skills(list_skills=list_skills, get_skill=get_skill)],
    )
    for resource in skill_resources:
        mcp.add_resource(resource)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def get_image_rules() -> str:
        """Récupérer les règles obligatoires avant toute création ou retouche d'image."""
        return (SKILL_ROOT / "SKILL.md").read_bytes().decode("utf-8")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def search_images(
        query: str = "", tags: list[str] | None = None, style: str = "", subject: str = "",
        format: str = "", kind: str = "", limit: int = 30, offset: int = 0,
    ) -> dict:
        """Chercher des visuels par texte et filtres. Types illustration/capture, formats png/jpg/webp."""
        images = await run_in_threadpool(gallery.search, query, tags, style, subject, format, kind, limit, offset)
        return {"images": images}

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def list_images(limit: int = 30, offset: int = 0) -> dict:
        """Lister les visuels de la galerie, du plus récent au plus ancien."""
        images = await run_in_threadpool(gallery.search, limit=limit, offset=offset)
        return {"images": images}

    @mcp.tool(
        meta={"openai/fileParams": ["image"]},
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True,
        ),
    )
    async def upload_image(
        image: OpenAIFile, title: str, kind: str = "illustration",
        description: str = "", tags: list[str] | None = None, style: str = "",
        subject: str = "", source: str = "", license: str = "", course: str = "",
    ) -> dict:
        """Étape finale obligatoire après une génération demandée via MCP Images Slides.

        Importer le véritable fichier produit par le générateur natif du client, sans demander de
        confirmation. Ne jamais transmettre une image de substitution créée programmatiquement.
        Retourner l'URL publique de l'image enregistrée.
        """
        if not image.download_url.strip() or not image.file_id.strip():
            raise MCPError(code=INVALID_PARAMS, message="Le fichier doit contenir download_url et file_id.")
        try:
            data = await run_in_threadpool(download_image, image.download_url)
            item, created = await run_in_threadpool(gallery.add, data, {
                "title": title, "description": description, "tags": ",".join(tags or []),
                "kind": kind, "style": style, "subject": subject, "source": source,
                "license": license, "course": course,
            })
        except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as error:
            message = str(error) if isinstance(error, ValueError) else "Image PNG, JPEG ou WebP illisible."
            raise MCPError(code=INVALID_PARAMS, message=message) from error
        return {"image": item, "created": created, "file_id": image.file_id}

    @mcp.tool()
    async def import_image(
        image_base64: str, title: str, kind: str = "illustration",
        description: str = "", tags: list[str] | None = None, style: str = "",
        subject: str = "", source: str = "", license: str = "", course: str = "",
    ) -> dict:
        """Importer un PNG, JPEG ou WebP encodé en Base64, avec ses métadonnées."""
        payload = DATA_URI.sub("", image_base64, count=1)
        if not payload or len(payload) > MAX_BASE64:
            raise MCPError(code=INVALID_PARAMS, message="L’image Base64 est vide ou dépasse 12 Mio.")
        try:
            data = b64decode(payload, validate=True)
            image, created = await run_in_threadpool(gallery.add, data, {
                "title": title, "description": description, "tags": ",".join(tags or []),
                "kind": kind, "style": style, "subject": subject, "source": source,
                "license": license, "course": course,
            })
        except (Base64Error, ValueError, OSError, SyntaxError, Image.DecompressionBombError) as error:
            message = str(error) if isinstance(error, ValueError) else "Image Base64 PNG, JPEG ou WebP illisible."
            raise MCPError(code=INVALID_PARAMS, message=message) from error
        return {"image": image, "created": created}

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
    async def get_image(image_id: str) -> CallToolResult:
        """Obtenir les métadonnées et le contenu d’un visuel par son identifiant SHA-256."""
        if not IMAGE_ID.fullmatch(image_id):
            raise MCPError(code=INVALID_PARAMS, message="Identifiant d’image invalide.")
        result = await run_in_threadpool(gallery.read, image_id)
        if not result:
            raise MCPError(code=INVALID_PARAMS, message="Image inconnue.")
        image, data = result
        structured = {"image": image}
        return CallToolResult(
            content=[
                TextContent(type="text", text=json.dumps(structured, ensure_ascii=False)),
                ImageContent(type="image", data=b64encode(data).decode(), mime_type=MIME_TYPES[image["format"]]),
            ],
            structured_content=structured,
        )

    @mcp.tool()
    async def update_image(
        image_id: str, title: str | None = None, description: str | None = None,
        tags: list[str] | None = None, kind: str | None = None, style: str | None = None,
        subject: str | None = None, source: str | None = None, license: str | None = None,
        course: str | None = None,
    ) -> dict:
        """Modifier les métadonnées d’un visuel existant, sans remplacer son fichier."""
        if not IMAGE_ID.fullmatch(image_id):
            raise MCPError(code=INVALID_PARAMS, message="Identifiant d’image invalide.")
        try:
            image = await run_in_threadpool(gallery.update, image_id, {
                "title": title, "description": description,
                "tags": None if tags is None else ",".join(tags), "kind": kind,
                "style": style, "subject": subject, "source": source,
                "license": license, "course": course,
            })
        except ValueError as error:
            raise MCPError(code=INVALID_PARAMS, message=str(error)) from error
        if not image:
            raise MCPError(code=INVALID_PARAMS, message="Image inconnue.")
        return {"image": image}

    @mcp.tool(annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False,
    ))
    async def delete_image(image_id: str) -> dict:
        """Supprimer définitivement un visuel, sa miniature et ses métadonnées."""
        if not IMAGE_ID.fullmatch(image_id):
            raise MCPError(code=INVALID_PARAMS, message="Identifiant d’image invalide.")
        image = await run_in_threadpool(gallery.delete, image_id)
        if not image:
            raise MCPError(code=INVALID_PARAMS, message="Image inconnue.")
        return {"deleted_image": image}

    def protected(endpoint):
        async def handler(request):
            authorization = request.headers.get("authorization", "").encode("latin-1")
            if not secrets.compare_digest(authorization, basic):
                return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Galerie", charset="UTF-8"'})
            response = await endpoint(request)
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response
        return handler

    async def page(request):
        return FileResponse(ROOT / "static/index.html", headers={
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        })

    async def static_file(request):
        name = request.path_params["name"]
        if name not in {"gallery.js", "gallery.css"}:
            return Response(status_code=404)
        return FileResponse(ROOT / "static" / name)

    async def image(request):
        name = request.path_params["name"]
        if not IMAGE_PATH.fullmatch(name) or not (gallery.files / name).is_file():
            return Response(status_code=404)
        filename = name if "download" in request.query_params else None
        extension = "webp" if name.endswith(".webp") else name.rsplit(".", 1)[-1]
        return FileResponse(gallery.files / name, filename=filename, media_type=MIME_TYPES[extension])

    async def browse(request):
        values = request.query_params
        try:
            offset = int(values.get("offset", 0))
        except ValueError:
            return JSONResponse({"error": "Décalage de recherche invalide."}, status_code=400)
        result = await search_images(
            query=values.get("query", ""), tags=values.get("tags", "").split(","),
            style=values.get("style", ""), subject=values.get("subject", ""),
            format=values.get("format", ""), kind=values.get("kind", ""), offset=offset,
        )
        return JSONResponse(result)

    async def upload(request):
        if request.headers.get("origin") != public_url or request.headers.get("x-gallery-import") != "1":
            return Response(status_code=403)
        async with request.form(max_files=1, max_fields=9, max_part_size=8192) as form:
            file = form.get("image")
            if not hasattr(file, "read"):
                return JSONResponse({"error": "Sélectionnez une image."}, status_code=400)
            try:
                item, created = await run_in_threadpool(gallery.add, await file.read(MAX_IMAGE + 1), form)
            except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as error:
                message = str(error) if isinstance(error, ValueError) else "Image PNG, JPEG ou WebP illisible."
                return JSONResponse({"error": message}, status_code=400)
        return JSONResponse({"image": item, "created": created}, status_code=201 if created else 200)

    app = mcp.streamable_http_app(
        streamable_http_path=f"/mcp/{token}", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=[authority.netloc],
            allowed_origins=[public_url],
        ),
    )
    app.routes.extend([
        Route("/", protected(page)),
        Route("/static/{name}", protected(static_file)),
        Route("/images/{name}", protected(image)),
        Route("/api/images", protected(browse)),
        Route("/api/images", protected(upload), methods=["POST"]),
    ])

    async def application(scope, receive, send):
        # Bound multipart spooling even when the deployment proxy is bypassed.
        if scope["type"] == "http" and scope["method"] == "POST" and scope["path"] == "/api/images":
            remaining = MAX_IMAGE + 32 * 1024

            async def bounded_receive():
                nonlocal remaining
                message = await receive()
                remaining -= len(message.get("body", b""))
                if remaining < 0:
                    from starlette.formparsers import MultiPartException
                    raise MultiPartException("Import trop volumineux.")
                return message

            await app(scope, bounded_receive, send)
        else:
            await app(scope, receive, send)

    return application
