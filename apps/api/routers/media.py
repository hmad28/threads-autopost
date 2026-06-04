from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.database import get_db
from threads_core.services.media import build_public_media_url, resolve_media_path, save_upload
from threads_core.services.settings_store import get_media_public_base_url

router = APIRouter()


@router.post("/upload")
async def upload_media(
    file: UploadFile = File(...),
    account_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    try:
        meta = await save_upload(file, account_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    public_url = None
    try:
        base = await get_media_public_base_url(db)
        if base:
            public_url = build_public_media_url(meta["id"], account_id)
    except ValueError:
        pass

    return {**meta, "public_url": public_url}


@router.get("/{media_id}")
async def serve_media(media_id: str, account_id: str | None = None):
    path = resolve_media_path(media_id, account_id)
    if not path or not path.exists():
        raise HTTPException(status_code=404, detail="Media not found")
    return FileResponse(path)


@router.get("/{account_id}/{media_id}")
async def serve_media_with_account(account_id: str, media_id: str):
    path = resolve_media_path(media_id, account_id)
    if not path or not path.exists():
        raise HTTPException(status_code=404, detail="Media not found")
    return FileResponse(path)
