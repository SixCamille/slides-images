import hashlib
import io
import os
import sqlite3
import tempfile
import unicodedata
from contextlib import closing
from pathlib import Path

from PIL import Image, ImageOps

FORMATS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
FIELDS = ("title", "description", "tags", "kind", "style", "subject", "source", "license", "course")
MAX_IMAGE = 12 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 32_000_000


def normalize(value):
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


class Gallery:
    def __init__(self, directory, base_url):
        self.directory = Path(directory)
        self.files = self.directory / "images"
        self.files.mkdir(parents=True, exist_ok=True)
        self.base_url = base_url.rstrip("/")
        with closing(self.connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS images (
                    id TEXT PRIMARY KEY, format TEXT NOT NULL, title TEXT NOT NULL,
                    description TEXT NOT NULL, tags TEXT NOT NULL, kind TEXT NOT NULL,
                    style TEXT NOT NULL, subject TEXT NOT NULL, source TEXT NOT NULL,
                    license TEXT NOT NULL, course TEXT NOT NULL
                )
            """)

    def connect(self):
        db = sqlite3.connect(self.directory / "gallery.sqlite3", timeout=10)
        db.row_factory = sqlite3.Row
        db.create_function("normalized", 1, normalize, deterministic=True)
        return db

    def result(self, row):
        item = dict(row)
        image_id = item["id"]
        item["tags"] = item["tags"].split(",") if item["tags"] else []
        item["url"] = f"{self.base_url}/images/{image_id}.{item['format']}"
        item["thumbnail_url"] = f"{self.base_url}/images/{image_id}.thumb.webp"
        return item

    def get(self, image_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM images WHERE id = ?", (image_id,)).fetchone()
        return self.result(row) if row else None

    def read(self, image_id):
        image = self.get(image_id)
        if not image:
            return None
        path = self.files / f"{image_id}.{image['format']}"
        try:
            return image, path.read_bytes()
        except FileNotFoundError:
            return None

    def search(self, query="", tags=None, style="", subject="", format="", kind="", limit=30, offset=0):
        where, params = [], []
        searchable = "title || ' ' || description || ' ' || tags || ' ' || subject || ' ' || style || ' ' || course"
        for word in normalize(query).split():
            where.append(f"instr(normalized({searchable}), ?) > 0")
            params.append(word)
        for tag in tags or []:
            if tag.strip():
                where.append("instr(',' || normalized(tags) || ',', ?) > 0")
                params.append(f",{normalize(tag.strip())},")
        for field, value in (("style", style), ("subject", subject), ("format", format), ("kind", kind)):
            if value.strip():
                where.append(f"normalized({field}) = ?")
                params.append(normalize(value.strip()))
        conditions = " AND ".join(where) or "1"
        with closing(self.connect()) as db:
            rows = db.execute(
                f"SELECT * FROM images WHERE {conditions} ORDER BY rowid DESC LIMIT ? OFFSET ?",
                [*params, min(max(limit, 1), 100), max(offset, 0)],
            ).fetchall()
        return [self.result(row) for row in rows]

    def add(self, data, metadata):
        if not data or len(data) > MAX_IMAGE:
            raise ValueError("Le fichier doit peser entre 1 octet et 12 Mio.")
        values = self.metadata(metadata)
        with Image.open(io.BytesIO(data), formats=list(FORMATS)) as source:
            if source.width * source.height > Image.MAX_IMAGE_PIXELS or getattr(source, "n_frames", 1) != 1:
                raise ValueError("L’image doit être fixe et ne pas dépasser 32 mégapixels.")
            extension = FORMATS[source.format]
            source.verify()
        with Image.open(io.BytesIO(data), formats=list(FORMATS)) as source:
            thumbnail = ImageOps.exif_transpose(source).convert("RGBA")
        thumbnail.thumbnail((480, 340))
        preview = io.BytesIO()
        thumbnail.save(preview, format="WEBP", quality=82)
        image_id = hashlib.sha256(data).hexdigest()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM images WHERE id = ?", (image_id,)).fetchone()
            if existing:
                return self.result(existing), False
            self.write_image(f"{image_id}.{extension}", data)
            self.write_image(f"{image_id}.thumb.webp", preview.getvalue())
            db.execute(
                """INSERT INTO images (id, format, title, description, tags, kind, style,
                   subject, source, license, course) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (image_id, extension, *values.values()),
            )
        return self.result({"id": image_id, "format": extension, **values}), True

    def update(self, image_id, changes):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM images WHERE id = ?", (image_id,)).fetchone()
            if not existing:
                return None
            values = self.metadata({
                field: existing[field] if changes.get(field) is None else changes[field]
                for field in FIELDS
            })
            assignments = ", ".join(f"{field} = ?" for field in FIELDS)
            db.execute(
                f"UPDATE images SET {assignments} WHERE id = ?",
                (*values.values(), image_id),
            )
        return self.result({"id": image_id, "format": existing["format"], **values})

    def delete(self, image_id):
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM images WHERE id = ?", (image_id,)).fetchone()
            if not existing:
                db.rollback()
                return None

            image = self.result(existing)
            staged = []
            try:
                for name in (f"{image_id}.{existing['format']}", f"{image_id}.thumb.webp"):
                    source = self.files / name
                    if not source.exists():
                        continue
                    with tempfile.NamedTemporaryFile(dir=self.files, delete=False) as temporary:
                        destination = Path(temporary.name)
                    destination.unlink()
                    os.replace(source, destination)
                    staged.append((source, destination))
                db.execute("DELETE FROM images WHERE id = ?", (image_id,))
                db.commit()
            except BaseException:
                db.rollback()
                for source, destination in reversed(staged):
                    if destination.exists():
                        os.replace(destination, source)
                raise

        for _, destination in staged:
            destination.unlink(missing_ok=True)
        return image

    def metadata(self, metadata):
        values = {field: str(metadata.get(field, "")).strip() for field in FIELDS}
        if not values["title"] or values["kind"] not in {"illustration", "capture"}:
            raise ValueError("Un titre et un type de visuel valide sont requis.")
        if any(len(value) > 2000 for value in values.values()):
            raise ValueError("Chaque champ est limité à 2 000 caractères.")
        values["tags"] = ",".join(dict.fromkeys(
            tag.strip() for tag in values["tags"].split(",") if tag.strip()
        ))
        return values

    def write_image(self, name, content):
        path = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.files, delete=False) as temporary:
                path = Path(temporary.name)
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(path, self.files / name)
        finally:
            if path:
                path.unlink(missing_ok=True)
