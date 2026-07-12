"""Log message normalization and template_id assignment."""

from __future__ import annotations

import hashlib
import re

from app.schemas import LogEventCreate

_UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_TRACE_RE = re.compile(r"trace-\d+", re.IGNORECASE)
_DURATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?(?:ms|s|sec|seconds|minutes|min)\b",
    re.IGNORECASE,
)
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def normalize_message(message: str) -> str:
    """Replace volatile tokens (UUIDs, IPs, numbers, durations) with placeholders."""
    text = message
    text = _UUID_RE.sub("{uuid}", text)
    text = _IP_RE.sub("{ip}", text)
    text = _TRACE_RE.sub("trace-{num}", text)
    text = _DURATION_RE.sub("{duration}", text)
    text = _NUM_RE.sub("{num}", text)
    return text


def compute_template_id(normalized_message: str) -> str:
    """Stable short hash for a normalized message pattern."""
    return hashlib.sha256(normalized_message.encode()).hexdigest()[:16]


def template_for_message(message: str) -> tuple[str, str]:
    """Return (normalized_pattern, template_id) for a raw log message."""
    pattern = normalize_message(message)
    return pattern, compute_template_id(pattern)


def enrich_event_template(event: LogEventCreate) -> LogEventCreate:
    """Assign template_id from normalized message pattern."""
    _, template_id = template_for_message(event.message)
    return event.model_copy(update={"template_id": template_id})


def enrich_events_templates(events: list[LogEventCreate]) -> list[LogEventCreate]:
    """Assign template_id to each event in a batch."""
    return [enrich_event_template(event) for event in events]
