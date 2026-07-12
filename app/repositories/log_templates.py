"""Data access helpers for normalized log templates."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LogTemplate

_MAX_EXAMPLES = 5


def get_template(db: Session, template_id: str) -> LogTemplate | None:
    return db.execute(
        select(LogTemplate).where(LogTemplate.template_id == template_id)
    ).scalar_one_or_none()


def upsert_template(
    db: Session,
    template_id: str,
    raw_message: str,
    seen_at: datetime,
) -> LogTemplate:
    """Insert or update a log template with a new raw example."""
    row = get_template(db, template_id)
    now = seen_at
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    if row is None:
        row = LogTemplate(
            template_id=template_id,
            raw_examples=[raw_message],
            first_seen=now,
            last_seen=now,
            occurrence_count=1,
        )
        db.add(row)
    else:
        examples = list(row.raw_examples or [])
        if raw_message not in examples:
            examples.append(raw_message)
            if len(examples) > _MAX_EXAMPLES:
                examples = examples[-_MAX_EXAMPLES:]
        row.raw_examples = examples
        row.last_seen = now
        row.occurrence_count += 1
    db.commit()
    db.refresh(row)
    return row


def upsert_templates_for_events(db: Session, events) -> None:
    """Update log_templates for a batch of ingested events."""
    for event in events:
        if not event.template_id:
            continue
        upsert_template(db, event.template_id, event.message, event.timestamp)
