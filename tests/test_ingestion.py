"""Ingestion parsing and API tests."""

import pathlib
from datetime import datetime, timezone

from app.services.ingestion import ingest_jsonl, parse_jsonl, parse_log_line
from app.schemas import LogEventCreate, LogLevel


def test_parse_valid_log_line():
    line = (
        '{"timestamp":"2026-07-12T10:00:00Z","level":"ERROR",'
        '"service":"api-gateway","message":"timeout","trace_id":"abc"}'
    )
    event, error = parse_log_line(line, 1)
    assert error is None
    assert event is not None
    assert event.level == LogLevel.ERROR
    assert event.service == "api-gateway"
    assert event.trace_id == "abc"


def test_parse_invalid_level():
    line = '{"timestamp":"2026-07-12T10:00:00Z","level":"CRITICAL","service":"x","message":"y"}'
    event, error = parse_log_line(line, 1)
    assert event is None
    assert "invalid level" in (error or "")


def test_parse_jsonl_mixed():
    content = """{"timestamp":"2026-07-12T10:00:00Z","level":"INFO","service":"a","message":"ok"}
not-json
{"timestamp":"2026-07-12T10:01:00Z","level":"ERROR","service":"b","message":"fail"}"""
    events, errors = parse_jsonl(content)
    assert len(events) == 2
    assert len(errors) == 1


def test_ingest_endpoint(client):
    path = pathlib.Path(__file__).resolve().parent.parent / "sample_logs.jsonl"
    with path.open("rb") as fh:
        response = client.post("/logs/ingest", files={"file": ("sample_logs.jsonl", fh, "application/jsonl")})
    assert response.status_code == 200
    body = response.json()
    assert body["ingested"] > 0
    assert body["errors"] == []


def test_ingest_batch_endpoint(client):
    payload = [
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "ERROR",
            "service": "payment-service",
            "message": "card declined",
        }
    ]
    response = client.post("/logs/ingest/batch", json=payload)
    assert response.status_code == 200
    assert response.json()["ingested"] == 1
