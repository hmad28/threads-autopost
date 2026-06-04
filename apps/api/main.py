import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from threads_core.config import get_settings
from threads_core.database import init_db
from threads_core.services.scraper import seed_default_sources

from routers import accounts, drafts, media, oauth, schedule, settings, topics


@asynccontextmanager
async def lifespan(app: FastAPI):
    from threads_core.config import reload_settings

    reload_settings()
    await init_db()
    from threads_core.database import get_session_factory

    async with get_session_factory()() as session:
        await seed_default_sources(session)
        await session.commit()
    yield


def create_app() -> FastAPI:
    app_settings = get_settings()
    app = FastAPI(title="Threads Autopost API", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            app_settings.web_url,
            "http://localhost:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(oauth.router, prefix="/api/oauth", tags=["oauth"])
    app.include_router(accounts.router, prefix="/api/accounts", tags=["accounts"])
    app.include_router(topics.router, prefix="/api/topics", tags=["topics"])
    app.include_router(drafts.router, prefix="/api/drafts", tags=["drafts"])
    app.include_router(schedule.router, prefix="/api/schedule", tags=["schedule"])
    app.include_router(settings.router, prefix="/api/settings", tags=["settings"])
    app.include_router(media.router, prefix="/api/media", tags=["media"])

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "database": "connected"}

    @app.get("/")
    async def root():
        return {
            "name": "Threads Autopost API",
            "docs": "/docs",
            "health": "/api/health",
            "dashboard": app_settings.web_url,
        }

    media_root = Path(app_settings.media_storage_path)
    media_root.mkdir(parents=True, exist_ok=True)
    app.mount("/media-files", StaticFiles(directory=str(media_root)), name="media-files")

    return app


app = create_app()
