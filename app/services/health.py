"""Health score and service-level metrics."""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.repositories import alerts as alert_repo
from app.repositories import log_events as log_repo
from app.schemas import HealthScoreResponse, ServiceMetricsResponse, ServiceMetric
from app.services.metrics import compute_rolling_baseline, get_error_metrics


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def compute_health_score(db: Session, window_minutes: int = 60) -> HealthScoreResponse:
    """Compute backend-driven health score from metrics and open alerts."""
    metrics = get_error_metrics(db, window_minutes=window_minutes, bucket_minutes=5)
    latest_bucket = metrics.buckets[-1] if metrics.buckets else None
    latest_rate = latest_bucket.error_rate if latest_bucket else 0.0
    baseline = max(metrics.baseline, 0.01)
    ratio = latest_rate / baseline

    open_alerts = alert_repo.count_open(db)
    high_alerts = alert_repo.count_open(db, severity="high")
    medium_alerts = alert_repo.count_open(db, severity="medium")

    score = 100.0
    score -= min(40.0, ratio * 12.0)
    score -= high_alerts * 15.0
    score -= medium_alerts * 8.0
    score -= min(20.0, open_alerts * 3.0)
    score = max(0, round(score))

    if score < 50 or high_alerts > 0:
        status = "critical"
    elif score < 80 or ratio > 2.0 or medium_alerts > 0:
        status = "degraded"
    else:
        status = "healthy"

    return HealthScoreResponse(
        score=score,
        status=status,
        total_errors=metrics.total_errors,
        baseline=metrics.baseline,
        latest_error_rate=latest_rate,
        error_rate_ratio=round(ratio, 2),
        open_alerts=open_alerts,
        high_severity_alerts=high_alerts,
        window_minutes=window_minutes,
    )


def get_service_metrics(db: Session, window_minutes: int = 60) -> ServiceMetricsResponse:
    """Per-service error counts for the dashboard breakdown."""
    since = _utc_now() - timedelta(minutes=window_minutes)
    counts = log_repo.count_by_service(db, since, level="ERROR")
    total = sum(counts.values())
    baseline = compute_rolling_baseline(db, lookback_minutes=max(window_minutes, 60))

    services = [
        ServiceMetric(
            service=service,
            error_count=count,
            share=round(count / total, 4) if total else 0.0,
        )
        for service, count in counts.items()
    ]

    return ServiceMetricsResponse(
        services=services,
        total_errors=total,
        baseline=baseline,
        window_minutes=window_minutes,
    )
