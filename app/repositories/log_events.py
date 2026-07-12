"""Data access helpers for log events."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LogEvent
from app.schemas import LogEventCreate


def bulk_insert(db: Session, events: list[LogEventCreate]) -> int:
    """Insert validated log events and return count."""
    if not events:
        return 0
    rows = [
        LogEvent(
            timestamp=event.timestamp,
            level=event.level.value,
            service=event.service,
            message=event.message,
            trace_id=event.trace_id,
            host=event.host,
            pod=event.pod,
            region=event.region,
            http_status=event.http_status,
            latency_ms=event.latency_ms,
            template_id=event.template_id,
        )
        for event in events
    ]
    db.add_all(rows)
    db.commit()
    return len(rows)


def count_errors_since(db: Session, since) -> int:
    """Count ERROR-level events since a timestamp."""
    return (
        db.scalar(
            select(func.count())
            .select_from(LogEvent)
            .where(LogEvent.level == "ERROR", LogEvent.timestamp >= since)
        )
        or 0
    )


def count_by_service(db: Session, since, level: str = "ERROR") -> dict[str, int]:
    """Return per-service event counts since a timestamp."""
    rows = db.execute(
        select(LogEvent.service, func.count())
        .where(LogEvent.level == level, LogEvent.timestamp >= since)
        .group_by(LogEvent.service)
        .order_by(func.count().desc())
    ).all()
    return {service: count for service, count in rows}
