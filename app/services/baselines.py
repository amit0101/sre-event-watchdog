"""Per-service EWMA baseline computation and updates."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import LogEvent
from app.repositories import service_baselines as baseline_repo
from app.services.metrics import compute_rolling_baseline


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _service_counts_in_window(
    db: Session, window_start: datetime, window_end: datetime, level: str = "ERROR"
) -> dict[str, int]:
    rows = db.execute(
        select(LogEvent.service, func.count())
        .where(
            LogEvent.level == level,
            LogEvent.timestamp >= window_start,
            LogEvent.timestamp < window_end,
        )
        .group_by(LogEvent.service)
    ).all()
    return {service: count for service, count in rows}


def update_service_baselines(
    db: Session,
    window_minutes: int | None = None,
    settings: Settings | None = None,
) -> None:
    """Refresh per-service EWMA baselines from the latest window."""
    cfg = settings or get_settings()
    window = window_minutes or cfg.detection_window_minutes
    now = _utc_now()
    window_start = now - timedelta(minutes=window)
    alpha = cfg.baseline_ewma_alpha

    counts = _service_counts_in_window(db, window_start, now, level="ERROR")
    for service, count in counts.items():
        current_rate = count / max(window, 1)
        existing = baseline_repo.get_baseline(db, service, "ERROR")
        previous_ewma = existing.error_rate_ewma if existing else 0.0
        ewma = alpha * current_rate + (1 - alpha) * previous_ewma
        baseline_repo.upsert_baseline(db, service, "ERROR", window_start, count, round(ewma, 4))

    # Also decay/update services with zero errors in window (maintain EWMA)
    all_services = db.execute(select(LogEvent.service).distinct()).scalars().all()
    for service in all_services:
        if service in counts:
            continue
        existing = baseline_repo.get_baseline(db, service, "ERROR")
        if existing is None:
            continue
        ewma = (1 - alpha) * existing.error_rate_ewma
        baseline_repo.upsert_baseline(db, service, "ERROR", window_start, 0, round(ewma, 4))


def get_effective_baseline(
    db: Session,
    service: str,
    settings: Settings | None = None,
) -> float:
    """Return per-service EWMA baseline, falling back to global when cold-starting."""
    cfg = settings or get_settings()
    row = baseline_repo.get_baseline(db, service, "ERROR")
    if row is None or row.window_samples < cfg.baseline_cold_start_windows:
        return compute_rolling_baseline(db, lookback_minutes=60)
    return row.error_rate_ewma


def service_spike_threshold(error_baseline: float, settings: Settings | None = None) -> int:
    """Minimum absolute error count for a service spike."""
    cfg = settings or get_settings()
    return max(cfg.fixed_error_threshold, int(3 * max(error_baseline, 1.0)))
