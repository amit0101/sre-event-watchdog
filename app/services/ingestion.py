"""Log ingestion service."""

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.repositories import log_events as log_repo
from app.schemas import IngestResponse, LogEventCreate, LogLevel


def _parse_timestamp(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        ts = value
    else:
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts


def parse_log_line(line: str, line_number: int) -> tuple[LogEventCreate | None, str | None]:
    """Parse a single JSONL line into a validated log event."""
    stripped = line.strip()
    if not stripped:
        return None, None
    try:
        raw = json.loads(stripped)
    except json.JSONDecodeError as exc:
        return None, f"line {line_number}: invalid JSON ({exc})"

    try:
        level = LogLevel(raw.get("level", "").upper())
    except ValueError:
        return None, f"line {line_number}: invalid level '{raw.get('level')}'"

    try:
        event = LogEventCreate(
            timestamp=_parse_timestamp(raw["timestamp"]),
            level=level,
            service=raw["service"],
            message=raw["message"],
            trace_id=raw.get("trace_id"),
            host=raw.get("host"),
            pod=raw.get("pod"),
            region=raw.get("region"),
            http_status=raw.get("http_status"),
            latency_ms=raw.get("latency_ms"),
            template_id=raw.get("template_id"),
        )
    except (KeyError, TypeError, ValueError) as exc:
        return None, f"line {line_number}: {exc}"

    return event, None


def parse_jsonl(content: str) -> tuple[list[LogEventCreate], list[str]]:
    """Parse JSONL content into validated events and parse errors."""
    events: list[LogEventCreate] = []
    errors: list[str] = []
    for idx, line in enumerate(content.splitlines(), start=1):
        event, error = parse_log_line(line, idx)
        if error:
            errors.append(error)
        elif event is not None:
            events.append(event)
    return events, errors


def count_errors_in_batch(events: list[LogEventCreate]) -> int:
    """Count ERROR-level events in a batch."""
    return sum(1 for e in events if e.level == LogLevel.ERROR)


def ingest_jsonl(db: Session, content: str) -> tuple[IngestResponse, int]:
    """Parse JSONL and persist valid events. Returns response and error count ingested."""
    from app.repositories import log_templates as template_repo
    from app.services.baselines import update_service_baselines
    from app.services.templating import enrich_events_templates

    events, errors = parse_jsonl(content)
    events = enrich_events_templates(events)
    ingested = log_repo.bulk_insert(db, events)
    if ingested:
        template_repo.upsert_templates_for_events(db, events)
        update_service_baselines(db)
    error_count = count_errors_in_batch(events)
    skipped = max(0, len(content.splitlines()) - ingested - len(errors))
    return (
        IngestResponse(ingested=ingested, skipped=skipped, errors=errors),
        error_count,
    )


def ingest_batch(db: Session, events: list[LogEventCreate]) -> tuple[IngestResponse, int]:
    """Persist a JSON array batch of log events."""
    from app.repositories import log_templates as template_repo
    from app.services.baselines import update_service_baselines
    from app.services.templating import enrich_events_templates

    events = enrich_events_templates(events)
    ingested = log_repo.bulk_insert(db, events)
    if ingested:
        template_repo.upsert_templates_for_events(db, events)
        update_service_baselines(db)
    error_count = count_errors_in_batch(events)
    return IngestResponse(ingested=ingested, skipped=0, errors=[]), error_count
