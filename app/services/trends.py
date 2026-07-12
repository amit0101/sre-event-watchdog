"""Window history recording and trend context for AI analysis."""

from datetime import datetime, timedelta, timezone

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LogEvent
from app.repositories import window_history as window_repo


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _align_window_start(window_end: datetime, window_minutes: int) -> datetime:
    """Align window start to a stable tumbling boundary."""
    aligned_end = window_end.replace(second=0, microsecond=0)
    minute_slot = (aligned_end.minute // window_minutes) * window_minutes
    aligned_end = aligned_end.replace(minute=minute_slot)
    return aligned_end - timedelta(minutes=window_minutes)


def _counts_for_service(
    db: Session,
    service: str,
    window_start: datetime,
    window_end: datetime,
) -> dict[str, int]:
    """Count log events by level for one service in a window."""
    rows = db.execute(
        select(LogEvent.level, func.count())
        .where(
            LogEvent.service == service,
            LogEvent.timestamp >= window_start,
            LogEvent.timestamp < window_end,
        )
        .group_by(LogEvent.level)
    ).all()
    counts = {level: count for level, count in rows}
    return {
        "error_count": counts.get("ERROR", 0),
        "warn_count": counts.get("WARN", 0),
        "info_count": counts.get("INFO", 0),
    }


def _services_in_window(db: Session, window_start: datetime, window_end: datetime) -> list[str]:
    return list(
        db.execute(
            select(LogEvent.service)
            .where(LogEvent.timestamp >= window_start, LogEvent.timestamp < window_end)
            .distinct()
        ).scalars().all()
    )


def _top_template_ids_for_service(
    db: Session,
    service: str,
    window_start: datetime,
    window_end: datetime,
    limit: int = 5,
) -> list[str]:
    rows = db.execute(
        select(LogEvent.template_id, func.count())
        .where(
            LogEvent.service == service,
            LogEvent.level == "ERROR",
            LogEvent.template_id.isnot(None),
            LogEvent.timestamp >= window_start,
            LogEvent.timestamp < window_end,
        )
        .group_by(LogEvent.template_id)
        .order_by(func.count().desc())
        .limit(limit)
    ).all()
    return [template_id for template_id, _ in rows]


def record_window_evaluation(
    db: Session,
    window_start: datetime,
    window_end: datetime,
    window_minutes: int,
) -> None:
    """Persist per-service window counts for every rule evaluation."""
    aligned_start = _align_window_start(window_end, window_minutes)
    services = _services_in_window(db, window_start, window_end)
    for service in services:
        counts = _counts_for_service(db, service, window_start, window_end)
        top_template_ids = _top_template_ids_for_service(db, service, window_start, window_end)
        window_repo.upsert_window(
            db,
            window_start=aligned_start,
            window_end=window_end,
            service=service,
            error_count=counts["error_count"],
            warn_count=counts["warn_count"],
            info_count=counts["info_count"],
            top_template_ids=top_template_ids,
        )


def _window_snapshot(row) -> dict[str, int]:
    return {
        "error_count": row.error_count,
        "warn_count": row.warn_count,
        "info_count": row.info_count,
    }


def build_trend_context(
    db: Session,
    service: str,
    current_counts: dict[str, int],
    window_minutes: int,
    window_end: datetime | None = None,
) -> dict:
    """
    Build trend payload from the last 3 windows for a service.

    Uses stored history for prior windows and live counts for the current window.
    """
    end = window_end or _utc_now()
    aligned_start = _align_window_start(end, window_minutes)
    prior = window_repo.get_recent_windows(db, service, limit=2, before=aligned_start)

    current = {
        "error_count": current_counts.get("error_count", 0),
        "warn_count": current_counts.get("warn_count", 0),
        "info_count": current_counts.get("info_count", 0),
    }

    minus_1 = _window_snapshot(prior[0]) if len(prior) >= 1 else {"error_count": 0, "warn_count": 0, "info_count": 0}
    minus_2 = _window_snapshot(prior[1]) if len(prior) >= 2 else {"error_count": 0, "warn_count": 0, "info_count": 0}

    prev_error = minus_1["error_count"]
    rate_of_change_pct = round(
        ((current["error_count"] - prev_error) / max(prev_error, 1)) * 100,
        2,
    )

    return {
        "service": service,
        "trend": {
            "window_minus_2": minus_2,
            "window_minus_1": minus_1,
            "window_current": current,
        },
        "rate_of_change_pct": rate_of_change_pct,
        "escalating": current["error_count"] > minus_1["error_count"] > minus_2["error_count"],
        "recovering": current["error_count"] < minus_1["error_count"] < minus_2["error_count"],
    }


def build_ai_trend_payload(
    db: Session,
    spiking_services: list[str],
    window_start: datetime,
    window_end: datetime,
    window_minutes: int,
) -> dict:
    """Build trend context for all spiking services (primary service first)."""
    if not spiking_services:
        return {}

    trends: dict[str, dict] = {}
    for service in spiking_services:
        counts = _counts_for_service(db, service, window_start, window_end)
        trends[service] = build_trend_context(
            db, service, counts, window_minutes, window_end=window_end
        )

    primary = spiking_services[0]
    return {
        "primary_service": primary,
        "trends_by_service": trends,
        **trends[primary],
    }
