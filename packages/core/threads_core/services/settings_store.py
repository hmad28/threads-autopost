from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.config import get_settings
from threads_core.models import AppSetting


async def get_setting(session: AsyncSession, key: str, default: str = "") -> str:
    row = await session.get(AppSetting, key)
    return row.value if row else default


async def set_setting(session: AsyncSession, key: str, value: str) -> None:
    row = await session.get(AppSetting, key)
    if row:
        row.value = value
    else:
        session.add(AppSetting(key=key, value=value))


async def get_media_public_base_url(session: AsyncSession) -> str:
    settings = get_settings()
    stored = await get_setting(session, "media_public_base_url")
    return stored or settings.media_public_base_url


async def get_all_settings(session: AsyncSession) -> dict[str, str]:
    settings = get_settings()
    result = await session.execute(select(AppSetting))
    stored = {row.key: row.value for row in result.scalars()}
    return {
        "ai_base_url": stored.get("ai_base_url", settings.ai_base_url),
        "ai_api_key": stored.get("ai_api_key", settings.ai_api_key),
        "ai_model": stored.get("ai_model", settings.ai_model),
        "media_public_base_url": stored.get(
            "media_public_base_url", settings.media_public_base_url
        ),
    }
