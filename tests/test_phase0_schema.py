"""Phase 0 schema enhancement tests."""

import pathlib

from sqlalchemy import inspect

from app.db import engine, init_test_db
from app.services.ingestion import parse_log_line


def test_phase0_tables_exist():
    init_test_db()
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {
        "log_events",
        "alerts",
        "service_baselines",
        "log_templates",
        "window_history",
    }.issubset(tables)


def test_phase0_log_event_columns():
    init_test_db()
    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("log_events")}
    assert {"host", "pod", "region", "http_status", "latency_ms", "template_id"}.issubset(cols)


def test_phase0_alert_columns():
    init_test_db()
    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("alerts")}
    assert {"resolution", "rule_severity", "ai_severity", "agreement"}.issubset(cols)


def test_parse_enriched_log_line():
    line = (
        '{"timestamp":"2026-07-12T10:00:00Z","level":"ERROR","service":"payment-service",'
        '"message":"timeout","trace_id":"abc","host":"host-a","pod":"pod-1",'
        '"region":"us-east-1","http_status":503,"latency_ms":2400}'
    )
    event, error = parse_log_line(line, 1)
    assert error is None
    assert event is not None
    assert event.host == "host-a"
    assert event.http_status == 503
    assert event.latency_ms == 2400


def test_ingest_enriched_logs(client):
    line = (
        '{"timestamp":"2026-07-12T10:00:00Z","level":"ERROR","service":"api-gateway",'
        '"message":"fail","host":"host-b","pod":"pod-2","region":"eu-west-1",'
        '"http_status":500,"latency_ms":1500}'
    )
    res = client.post(
        "/logs/ingest/raw",
        content=line,
        headers={"Content-Type": "application/x-ndjson"},
    )
    assert res.status_code == 200
    assert res.json()["ingested"] == 1


def test_generator_enriched_fields():
    from generate_logs import generate_logs

    logs = generate_logs(20, enriched=True)
    assert all("host" in log and "http_status" in log for log in logs)
    errors = [log for log in logs if log["level"] == "ERROR"]
    if errors:
        assert all(log["http_status"] >= 500 for log in errors)
        assert all(log["latency_ms"] >= 800 for log in errors)


def test_sample_logs_has_enriched_fields():
    path = pathlib.Path(__file__).resolve().parent.parent / "sample_logs.jsonl"
    import json

    first = json.loads(path.read_text().splitlines()[0])
    assert "host" in first
    assert "latency_ms" in first
