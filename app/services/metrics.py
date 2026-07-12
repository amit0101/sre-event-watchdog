"""Windowed error metrics and baseline computation."""

from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LogEvent
from app.schemas import ErrorBucket, MetricsErrorsResponse
from app.services.templating import normalize_message


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize DB datetimes for safe comparison (SQLite may return naive values)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_rolling_baseline(db: Session, lookback_minutes: int = 60) -> float:
    """Average errors per minute over the lookback window (excluding the latest bucket)."""
    now = _utc_now()
    start = now - timedelta(minutes=lookback_minutes)
    total_errors = db.scalar(
        select(func.count())
        .select_from(LogEvent)
        .where(LogEvent.level == "ERROR", LogEvent.timestamp >= start, LogEvent.timestamp < now)
    ) or 0
    if lookback_minutes <= 0:
        return 0.0
    return round(total_errors / lookback_minutes, 4)


def get_error_metrics(
    db: Session,
    window_minutes: int = 60,
    bucket_minutes: int = 5,
) -> MetricsErrorsResponse:
    """Return time-bucketed error counts and rates for charting."""
    now = _utc_now()
    window_start = now - timedelta(minutes=window_minutes)
    baseline = compute_rolling_baseline(db, lookback_minutes=max(window_minutes, 60))

    rows = [
        _ensure_utc(ts)
        for ts in db.execute(
            select(LogEvent.timestamp)
            .where(LogEvent.level == "ERROR", LogEvent.timestamp >= window_start)
            .order_by(LogEvent.timestamp.asc())
        ).scalars().all()
    ]

    bucket_seconds = bucket_minutes * 60
    buckets: list[ErrorBucket] = []
    total_errors = len(rows)

    cursor = _ensure_utc(window_start)
    while cursor < now:
        bucket_end = min(cursor + timedelta(minutes=bucket_minutes), now)
        count = sum(1 for ts in rows if cursor <= ts < bucket_end)
        duration_minutes = max((bucket_end - cursor).total_seconds() / 60.0, 0.001)
        buckets.append(
            ErrorBucket(
                bucket_start=cursor,
                bucket_end=bucket_end,
                error_count=count,
                error_rate=round(count / duration_minutes, 4),
            )
        )
        cursor = bucket_end

    return MetricsErrorsResponse(
        buckets=buckets,
        total_errors=total_errors,
        baseline=baseline,
        window_minutes=window_minutes,
        bucket_minutes=bucket_minutes,
    )


def _bucket_timeseries(
    timestamps: list[datetime],
    window_start: datetime,
    window_end: datetime,
    bucket_minutes: int,
) -> list[dict]:
    cursor = _ensure_utc(window_start)
    end = _ensure_utc(window_end)
    buckets: list[dict] = []
    while cursor < end:
        bucket_end = min(cursor + timedelta(minutes=bucket_minutes), end)
        count = sum(1 for ts in timestamps if cursor <= ts < bucket_end)
        duration_minutes = max((bucket_end - cursor).total_seconds() / 60.0, 0.001)
        buckets.append(
            {
                "bucket_start": cursor,
                "bucket_end": bucket_end,
                "count": count,
                "rate": round(count / duration_minutes, 4),
            }
        )
        cursor = bucket_end
    return buckets


def get_timeseries_metrics(
    db: Session,
    window_minutes: int = 60,
    bucket_minutes: int = 5,
    level: str | None = None,
    service: str | None = None,
) -> dict:
    """Return filterable time-bucketed event counts for dashboard charts."""
    now = _utc_now()
    window_start = now - timedelta(minutes=window_minutes)
    stmt = select(LogEvent.timestamp).where(
        LogEvent.timestamp >= window_start,
        LogEvent.timestamp < now,
    )
    if level and level.upper() != "ALL":
        stmt = stmt.where(LogEvent.level == level.upper())
    if service and service.lower() != "all":
        stmt = stmt.where(LogEvent.service == service)

    rows = [_ensure_utc(ts) for ts in db.execute(stmt.order_by(LogEvent.timestamp.asc())).scalars().all()]
    buckets = _bucket_timeseries(rows, window_start, now, bucket_minutes)
    baseline_level = "ERROR" if not level or level.upper() in {"ALL", "ERROR"} else None
    baseline = (
        compute_rolling_baseline(db, lookback_minutes=max(window_minutes, 60))
        if baseline_level == "ERROR"
        else 0.0
    )
    return {
        "buckets": buckets,
        "total": len(rows),
        "baseline": baseline,
        "window_minutes": window_minutes,
        "bucket_minutes": bucket_minutes,
        "level": level.upper() if level else "ERROR",
        "service": service,
    }


def get_level_summary(
    db: Session,
    window_minutes: int = 60,
    service: str | None = None,
) -> dict:
    """Count events by log level for dashboard filters."""
    now = _utc_now()
    window_start = now - timedelta(minutes=window_minutes)
    stmt = (
        select(LogEvent.level, func.count())
        .where(LogEvent.timestamp >= window_start, LogEvent.timestamp < now)
        .group_by(LogEvent.level)
    )
    if service and service.lower() != "all":
        stmt = stmt.where(LogEvent.service == service)
    rows = db.execute(stmt).all()
    levels = [{"level": level, "count": count} for level, count in rows]
    return {
        "levels": levels,
        "window_minutes": window_minutes,
        "service": service,
    }


def aggregate_window_summary(
    db: Session,
    window_start: datetime,
    window_end: datetime,
) -> dict:
    """Build aggregated context for detection and AI analysis."""
    errors = db.execute(
        select(LogEvent)
        .where(
            LogEvent.level == "ERROR",
            LogEvent.timestamp >= window_start,
            LogEvent.timestamp < window_end,
        )
        .order_by(LogEvent.timestamp.desc())
    ).scalars().all()

    service_counts = Counter(e.service for e in errors)
    template_counts = Counter(e.template_id for e in errors if e.template_id)
    samples = [
        {
            "timestamp": e.timestamp.isoformat(),
            "service": e.service,
            "message": e.message,
            "trace_id": e.trace_id,
            "template_id": e.template_id,
        }
        for e in errors[:10]
    ]

    top_templates = []
    for template_id, cnt in template_counts.most_common(5):
        example_event = next((e for e in errors if e.template_id == template_id), None)
        pattern = example_event.message if example_event else ""
        if example_event:
            pattern = normalize_message(example_event.message)
        top_templates.append(
            {
                "template_id": template_id,
                "pattern": pattern,
                "example": example_event.message if example_event else "",
                "count": cnt,
            }
        )

    return {
        "error_count": len(errors),
        "service_counts": dict(service_counts),
        "top_messages": top_templates,
        "top_templates": top_templates,
        "samples": samples,
    }
