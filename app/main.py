"""FastAPI application factory."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.alerts import router as alerts_router
from app.api.analyze import router as analyze_router
from app.api.health import router as health_router
from app.api.ingest import router as ingest_router
from app.api.metrics import router as metrics_router
from app.api.webhook import router as webhook_router
from app.config import Settings, get_settings
from app.db import init_db
from app.services.scheduler import start_scheduler, stop_scheduler

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Validate configuration, migrate DB, and start scheduler."""
    settings = get_settings()
    app.state.settings = settings
    init_db()
    start_scheduler()
    yield
    stop_scheduler()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application."""
    if settings is not None:
        get_settings.cache_clear()

    resolved = settings or get_settings()

    app = FastAPI(
        title=resolved.app_name,
        version=resolved.app_version,
        description="API-first Intelligent Observability & Event Watchdog",
        lifespan=lifespan,
    )

    app.include_router(health_router)
    app.include_router(ingest_router)
    app.include_router(metrics_router)
    app.include_router(analyze_router)
    app.include_router(alerts_router)
    app.include_router(webhook_router)

    if FRONTEND_DIST.exists():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")

    return app


app = create_app()
