"""Data access helpers for per-service baselines."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ServiceBaseline


def get_baseline(db: Session, service: str, level: str = "ERROR") -> ServiceBaseline | None:
    """Fetch baseline row for a service/level pair."""
    return db.execute(
        select(ServiceBaseline).where(
            ServiceBaseline.service == service,
            ServiceBaseline.level == level,
        )
    ).scalar_one_or_none()


def upsert_baseline(
    db: Session,
    service: str,
    level: str,
    window_start: datetime,
    error_count: int,
    error_rate_ewma: float,
) -> ServiceBaseline:
    """Insert or update a service baseline row."""
    row = get_baseline(db, service, level)
    now = datetime.now(timezone.utc)
    if row is None:
        row = ServiceBaseline(
            service=service,
            level=level,
            window_start=window_start,
            error_count=error_count,
            error_rate_ewma=error_rate_ewma,
            window_samples=1,
            updated_at=now,
        )
        db.add(row)
    else:
        row.window_start = window_start
        row.error_count = error_count
        row.error_rate_ewma = error_rate_ewma
        row.window_samples += 1
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return row
