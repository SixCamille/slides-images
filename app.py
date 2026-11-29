import hashlib
import os
import re
import secrets
from base64 import b64encode
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from PIL import Image
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.resources import TextResource
from mcp.server.skills import Skills
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from mcp.shared.skills import GetSkillResult, ListSkillsResult, Skill, SkillResource
from mcp.types import INVALID_PARAMS
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from gallery import MAX_IMAGE, Gallery

ROOT = Path(__file__).resolve().parent
SKILL_URI = "skill://slide-image/SKILL.md"
IMAGE_PATH = re.compile(r"[0-9a-f]{64}\.(?:png|jpg|webp|thumb\.webp)")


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
    raw_skill = (ROOT / "SKILLS/slide-image/SKILL.md").read_bytes()
    skill_text = raw_skill.decode()
    frontmatter = yaml.safe_load(skill_text.split("---", 2)[1])
    entry = Skill(uri=SKILL_URI, frontmatter=frontmatter, resources=[
        SkillResource(uri=SKILL_URI, digest=f"sha256:{hashlib.sha256(raw_skill).hexdigest()}", size=len(raw_skill))
    ])

    async def list_skills(context, params):
        return ListSkillsResult(skills=[entry])

    async def get_skill(context, params):
        if str(params.uri) != SKILL_URI:
            raise MCPError(code=INVALID_PARAMS, message="Skill inconnu.")
        return GetSkillResult(skill=entry)

    mcp = MCPServer("Visuels pour les slides", extensions=[Skills(list_skills=list_skills, get_skill=get_skill)])
    mcp.add_resource(TextResource(uri=SKILL_URI, name="SKILL.md", mime_type="text/markdown", text=skill_text))

    @mcp.tool()
    async def search_images(
        query: str = "", tags: list[str] | None = None, style: str = "", subject: str = "",
        format: str = "", kind: str = "", limit: int = 30, offset: int = 0,
    ) -> dict:
        """Chercher des visuels par texte et filtres. Types illustration/capture, formats png/jpg/webp."""
        images = await run_in_threadpool(gallery.search, query, tags, style, subject, format, kind, limit, offset)
        return {"images": images}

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
        return FileResponse(gallery.files / name, filename=filename)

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
