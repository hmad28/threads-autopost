import mimetypes
import uuid
from pathlib import Path

from fastapi import UploadFile
from PIL import Image

from threads_core.config import get_settings

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_SIZE_BYTES = 8 * 1024 * 1024


def get_media_dir(account_id: str | None = None) -> Path:
    settings = get_settings()
    base = Path(settings.media_storage_path)
    if account_id:
        base = base / account_id
    base.mkdir(parents=True, exist_ok=True)
    return base


async def save_upload(file: UploadFile, account_id: str | None = None) -> dict:
    ext = Path(file.filename or "upload.jpg").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        ext = ".jpg"

    media_id = str(uuid.uuid4())
    dest_dir = get_media_dir(account_id)
    filename = f"{media_id}{ext}"
    dest_path = dest_dir / filename

    content = await file.read()
    if len(content) > MAX_SIZE_BYTES:
        raise ValueError(f"File exceeds {MAX_SIZE_BYTES // (1024*1024)}MB limit")

    dest_path.write_bytes(content)

    try:
        with Image.open(dest_path) as img:
            width, height = img.size
    except Exception:
        width, height = 0, 0

    mime = mimetypes.guess_type(filename)[0] or "image/jpeg"
    return {
        "id": media_id,
        "filename": filename,
        "path": str(dest_path),
        "mime_type": mime,
        "size_bytes": len(content),
        "width": width,
        "height": height,
    }


def resolve_media_path(media_id: str, account_id: str | None = None) -> Path | None:
    for directory in [get_media_dir(account_id), get_media_dir(None)]:
        for ext in ALLOWED_EXTENSIONS:
            candidate = directory / f"{media_id}{ext}"
            if candidate.exists():
                return candidate
    return None


def build_public_media_url(media_id: str, account_id: str | None = None) -> str:
    settings = get_settings()
    base = settings.media_public_base_url.rstrip("/")
    if not base:
        raise ValueError(
            "MEDIA_PUBLIC_BASE_URL is not configured. "
            "Set it to your Cloudflare Tunnel or ngrok URL."
        )
    path = f"/api/media/{media_id}"
    if account_id:
        path = f"/api/media/{account_id}/{media_id}"
    return f"{base}{path}"
