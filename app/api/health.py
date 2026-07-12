"""Health and readiness endpoints."""

from fastapi import APIRouter

from app.config import get_settings
from app.db import check_db_connection
from app.schemas import HealthResponse, ReadyResponse
from app.services.scheduler import _scheduler

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness probe — process is up."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get("/ready", response_model=ReadyResponse)
def ready() -> ReadyResponse:
    """Readiness probe — database reachable and scheduler state."""
    db_ok = check_db_connection()
    scheduler_state = "running" if _scheduler and _scheduler.running else "stopped"
    return ReadyResponse(
        status="ok" if db_ok else "degraded",
        database="reachable" if db_ok else "unreachable",
        scheduler=scheduler_state,
    )
