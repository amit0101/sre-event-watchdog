"""Error metrics and health score API."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import (
    HealthScoreResponse,
    MetricsErrorsResponse,
    MetricsLevelsResponse,
    MetricsTimeseriesResponse,
    ServiceMetricsResponse,
    TimeseriesBucket,
)
from app.services.health import compute_health_score, get_service_metrics
from app.services.metrics import get_error_metrics, get_level_summary, get_timeseries_metrics

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/errors", response_model=MetricsErrorsResponse)
def metrics_errors(
    window_minutes: int = Query(default=60, ge=5, le=1440),
    bucket_minutes: int = Query(default=5, ge=1, le=60),
    db: Session = Depends(get_db),
) -> MetricsErrorsResponse:
    """Return time-bucketed error counts and rolling baseline."""
    return get_error_metrics(db, window_minutes=window_minutes, bucket_minutes=bucket_minutes)


@router.get("/health", response_model=HealthScoreResponse)
def metrics_health(
    window_minutes: int = Query(default=60, ge=5, le=1440),
    db: Session = Depends(get_db),
) -> HealthScoreResponse:
    """Return backend-computed health score and status."""
    return compute_health_score(db, window_minutes=window_minutes)


@router.get("/services", response_model=ServiceMetricsResponse)
def metrics_services(
    window_minutes: int = Query(default=60, ge=5, le=1440),
    db: Session = Depends(get_db),
) -> ServiceMetricsResponse:
    """Return per-service error breakdown."""
    return get_service_metrics(db, window_minutes=window_minutes)


@router.get("/timeseries", response_model=MetricsTimeseriesResponse)
def metrics_timeseries(
    window_minutes: int = Query(default=60, ge=5, le=1440),
    bucket_minutes: int = Query(default=5, ge=1, le=60),
    level: str = Query(default="ERROR", description="INFO, WARN, ERROR, or ALL"),
    service: str | None = Query(default=None, description="Filter by service name"),
    db: Session = Depends(get_db),
) -> MetricsTimeseriesResponse:
    """Return filterable time-bucketed counts for dashboard charts."""
    data = get_timeseries_metrics(
        db,
        window_minutes=window_minutes,
        bucket_minutes=bucket_minutes,
        level=level,
        service=service,
    )
    return MetricsTimeseriesResponse(
        buckets=[TimeseriesBucket(**b) for b in data["buckets"]],
        total=data["total"],
        baseline=data["baseline"],
        window_minutes=data["window_minutes"],
        bucket_minutes=data["bucket_minutes"],
        level=data["level"],
        service=data["service"],
    )


@router.get("/levels", response_model=MetricsLevelsResponse)
def metrics_levels(
    window_minutes: int = Query(default=60, ge=5, le=1440),
    service: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> MetricsLevelsResponse:
    """Return per-level event counts for chart filter chips."""
    data = get_level_summary(db, window_minutes=window_minutes, service=service)
    return MetricsLevelsResponse.model_validate(data)
