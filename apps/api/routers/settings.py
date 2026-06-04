from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.config import get_settings
from threads_core.database import get_db
from threads_core.schemas import AISettingsOut, AISettingsUpdate, AppSettingsOut, AppSettingsUpdate
from threads_core.services.settings_store import get_all_settings, set_setting

router = APIRouter()


@router.get("/ai", response_model=AISettingsOut)
async def get_ai_settings(db: AsyncSession = Depends(get_db)):
    cfg = await get_all_settings(db)
    return AISettingsOut(
        ai_base_url=cfg["ai_base_url"],
        ai_api_key=cfg["ai_api_key"],
        ai_model=cfg["ai_model"],
    )


@router.put("/ai", response_model=AISettingsOut)
async def update_ai_settings(body: AISettingsUpdate, db: AsyncSession = Depends(get_db)):
    if body.ai_base_url is not None:
        await set_setting(db, "ai_base_url", body.ai_base_url)
    if body.ai_api_key is not None:
        await set_setting(db, "ai_api_key", body.ai_api_key)
    if body.ai_model is not None:
        await set_setting(db, "ai_model", body.ai_model)
    cfg = await get_all_settings(db)
    return AISettingsOut(
        ai_base_url=cfg["ai_base_url"],
        ai_api_key=cfg["ai_api_key"],
        ai_model=cfg["ai_model"],
    )


@router.get("/app", response_model=AppSettingsOut)
async def get_app_settings(db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    cfg = await get_all_settings(db)
    return AppSettingsOut(
        media_public_base_url=cfg["media_public_base_url"],
        meta_app_id=settings.meta_app_id,
        meta_redirect_uri=settings.meta_redirect_uri,
        web_url=settings.web_url,
    )


@router.put("/app", response_model=AppSettingsOut)
async def update_app_settings(body: AppSettingsUpdate, db: AsyncSession = Depends(get_db)):
    if body.media_public_base_url is not None:
        await set_setting(db, "media_public_base_url", body.media_public_base_url)
    return await get_app_settings(db)
