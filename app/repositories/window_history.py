"""Data access helpers for window history."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WindowHistory


def upsert_window(
    db: Session,
    window_start: datetime,
    window_end: datetime,
    service: str,
    error_count: int,
    warn_count: int,
    info_count: int,
    top_template_ids: list[str] | None = None,
) -> WindowHistory:
    """Insert or update a window history row for a service."""
    row = db.execute(
        select(WindowHistory).where(
            WindowHistory.window_start == window_start,
            WindowHistory.service == service,
        )
    ).scalar_one_or_none()

    templates = top_template_ids or []
    if row is None:
        row = WindowHistory(
            window_start=window_start,
            window_end=window_end,
            service=service,
            error_count=error_count,
            warn_count=warn_count,
            info_count=info_count,
            top_template_ids=templates,
        )
        db.add(row)
    else:
        row.window_end = window_end
        row.error_count = error_count
        row.warn_count = warn_count
        row.info_count = info_count
        row.top_template_ids = templates

    db.commit()
    db.refresh(row)
    return row


def get_recent_windows(
    db: Session,
    service: str,
    limit: int = 3,
    before: datetime | None = None,
) -> list[WindowHistory]:
    """Return the most recent window history rows for a service."""
    stmt = select(WindowHistory).where(WindowHistory.service == service)
    if before is not None:
        stmt = stmt.where(WindowHistory.window_start <= before)
    stmt = stmt.order_by(WindowHistory.window_start.desc()).limit(limit)
    return list(db.execute(stmt).scalars().all())
