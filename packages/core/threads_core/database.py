from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from threads_core.config import get_settings
from threads_core.models import Base

_engine = None
_session_factory = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(settings.database_url, echo=False)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_factory


async def init_db() -> None:
    settings = get_settings()
    db_path = settings.database_url.replace("sqlite+aiosqlite:///", "")
    if db_path.startswith("./"):
        from pathlib import Path

        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)

    media_path = settings.media_storage_path
    from pathlib import Path

    Path(media_path).mkdir(parents=True, exist_ok=True)

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_migrate_sqlite_schema)


def _migrate_sqlite_schema(conn) -> None:
    from sqlalchemy import text

    rows = conn.execute(text("PRAGMA table_info(topics)")).fetchall()
    columns = {row[1] for row in rows}
    if "published_at" not in columns:
        conn.execute(text("ALTER TABLE topics ADD COLUMN published_at DATETIME"))
    if "source_name" not in columns:
        conn.execute(text("ALTER TABLE topics ADD COLUMN source_name VARCHAR(128) DEFAULT ''"))


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
