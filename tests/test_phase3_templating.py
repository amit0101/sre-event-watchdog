"""Phase 3 log pattern clustering tests."""

from datetime import datetime, timedelta, timezone

from app.repositories import log_templates as template_repo
from app.schemas import LogEventCreate, LogLevel
from app.services.dedup import compute_dedup_key
from app.services.detection import detect_spike
from app.services.ingestion import ingest_batch
from app.services.metrics import aggregate_window_summary
from app.services.templating import normalize_message, template_for_message


def test_normalize_strips_volatile_tokens():
    msg = "Request failed trace-123456 for user 8f14e45f-ceea-467a-9a5c-2c0b4f8a9e12 from 10.0.0.5 after 450ms"
    pattern = normalize_message(msg)
    assert "trace-{num}" in pattern
    assert "{uuid}" in pattern
    assert "{ip}" in pattern
    assert "{duration}" in pattern
    assert "123456" not in pattern
    assert "10.0.0.5" not in pattern


def test_same_pattern_different_trace_ids_share_template_id():
    a = "Connection timeout trace-111111 to payment-service"
    b = "Connection timeout trace-999999 to payment-service"
    _, tid_a = template_for_message(a)
    _, tid_b = template_for_message(b)
    assert tid_a == tid_b


def test_templates_stored_on_ingest(db):
    now = datetime.now(timezone.utc)
    events = [
        LogEventCreate(
            timestamp=now,
            level=LogLevel.ERROR,
            service="payment-service",
            message=f"timeout trace-{i}",
            trace_id=f"trace-{i}",
        )
        for i in range(3)
    ]
    ingest_batch(db, events)
    pattern, template_id = template_for_message("timeout trace-0")
    row = template_repo.get_template(db, template_id)
    assert row is not None
    assert row.occurrence_count == 3
    assert len(row.raw_examples) >= 1


def test_aggregate_uses_template_counts(db):
    now = datetime.now(timezone.utc)
    ingest_batch(
        db,
        [
            LogEventCreate(
                timestamp=now,
                level=LogLevel.ERROR,
                service="payment-service",
                message=f"db reset trace-{i}",
            )
            for i in range(5)
        ]
        + [
            LogEventCreate(
                timestamp=now,
                level=LogLevel.ERROR,
                service="payment-service",
                message="single unique failure",
            )
        ],
    )
    summary = aggregate_window_summary(db, now.replace(microsecond=0), now.replace(microsecond=0) + timedelta(minutes=5))
    assert summary["top_templates"][0]["count"] == 5
    assert "trace-{num}" in summary["top_templates"][0]["pattern"]


def test_dedup_uses_template_id_not_raw_message(db):
    now = datetime.now(timezone.utc)
    ingest_batch(
        db,
        [
            LogEventCreate(
                timestamp=now,
                level=LogLevel.ERROR,
                service="payment-service",
                message=f"burst trace-{i}",
            )
            for i in range(12)
        ],
    )
    spike_a = detect_spike(db, window_minutes=5)
    spike_b = detect_spike(db, window_minutes=5)
    assert spike_a.services["top_templates"][0]["template_id"]
    assert compute_dedup_key(spike_a) == compute_dedup_key(spike_b)
