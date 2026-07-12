"""Refinement sprint tests: ack lifecycle, timeseries, webhook hardening."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.models import Alert
from app.services.alerting import build_webhook_payload, dispatch_webhook, format_slack_blocks


def test_ack_alert_endpoint(client):
    now = datetime.now(timezone.utc).isoformat()
    with patch("app.services.analysis.analyze_with_ai") as mock_ai:
        from app.schemas import AIAnalysisResult

        mock_ai.return_value = (
            AIAnalysisResult(is_anomaly=True, severity="high", likely_cause="Spike", confidence=0.9),
            "openai",
        )
        client.post(
            "/logs/ingest/batch",
            json=[
                {
                    "timestamp": now,
                    "level": "ERROR",
                    "service": "payment-service",
                    "message": f"err {i}",
                }
                for i in range(15)
            ],
        )
        analyze = client.post("/analyze", json={"window_minutes": 5}).json()
    alert_id = analyze["alert"]["id"]

    ack = client.patch(f"/alerts/{alert_id}/ack", json={"ack_by": "oncall"})
    assert ack.status_code == 200
    assert ack.json()["status"] == "ack"
    assert ack.json()["services"]["ack"]["by"] == "oncall"


def test_resolve_sets_resolved_status(client):
    now = datetime.now(timezone.utc).isoformat()
    with patch("app.services.analysis.analyze_with_ai") as mock_ai:
        from app.schemas import AIAnalysisResult

        mock_ai.return_value = (
            AIAnalysisResult(is_anomaly=True, severity="medium", likely_cause="Spike", confidence=0.8),
            "openai",
        )
        client.post(
            "/logs/ingest/batch",
            json=[
                {
                    "timestamp": now,
                    "level": "ERROR",
                    "service": "inventory-service",
                    "message": f"fail {i}",
                }
                for i in range(15)
            ],
        )
        analyze = client.post("/analyze", json={"window_minutes": 5}).json()
    alert_id = analyze["alert"]["id"]

    resolve = client.patch(
        f"/alerts/{alert_id}/resolution",
        json={"resolution": "true_positive", "resolved_by": "sre"},
    )
    assert resolve.status_code == 200
    assert resolve.json()["status"] == "resolved"


def test_metrics_timeseries_level_filter(client, db):
    from app.schemas import LogEventCreate, LogLevel
    from app.services.ingestion import ingest_batch

    now = datetime.now(timezone.utc)
    ingest_batch(
        db,
        [
            LogEventCreate(timestamp=now, level=LogLevel.ERROR, service="api-gateway", message="e1"),
            LogEventCreate(timestamp=now, level=LogLevel.WARN, service="api-gateway", message="w1"),
            LogEventCreate(timestamp=now, level=LogLevel.INFO, service="api-gateway", message="i1"),
        ],
    )
    errors = client.get("/metrics/timeseries?window_minutes=60&level=ERROR").json()
    all_levels = client.get("/metrics/timeseries?window_minutes=60&level=ALL").json()
    assert errors["total"] == 1
    assert all_levels["total"] == 3


def test_metrics_levels_endpoint(client, db):
    from app.schemas import LogEventCreate, LogLevel
    from app.services.ingestion import ingest_batch

    now = datetime.now(timezone.utc)
    ingest_batch(
        db,
        [
            LogEventCreate(timestamp=now, level=LogLevel.ERROR, service="auth-service", message="e"),
            LogEventCreate(timestamp=now, level=LogLevel.WARN, service="auth-service", message="w"),
        ],
    )
    levels = client.get("/metrics/levels?window_minutes=60").json()
    by_name = {item["level"]: item["count"] for item in levels["levels"]}
    assert by_name["ERROR"] == 1
    assert by_name["WARN"] == 1


def test_slack_block_kit_payload():
    alert = Alert(
        id=7,
        window_start=datetime.now(timezone.utc),
        window_end=datetime.now(timezone.utc),
        severity="high",
        error_count=18,
        baseline=1.2,
        services={"needs_review": True},
        summary="Spike in payment-service",
        webhook_status="pending",
        likely_cause="Upstream auth failures",
        dedup_key="x",
        status="open",
        trigger_source="manual",
        rule_severity="high",
        ai_severity="medium",
        agreement=False,
    )
    payload = build_webhook_payload(alert)
    slack = format_slack_blocks(payload)
    assert "blocks" in slack
    assert slack["blocks"][0]["type"] == "header"
    assert "Needs review" in slack["blocks"][2]["text"]["text"] or "needs review" in slack["blocks"][2]["text"]["text"].lower()


@patch("app.services.alerting._post_webhook")
def test_webhook_retries_on_failure(mock_post):
    mock_response = MagicMock()
    mock_response.is_success = False
    mock_response.status_code = 503
    mock_post.return_value = mock_response

    alert = Alert(
        id=3,
        window_start=datetime.now(timezone.utc),
        window_end=datetime.now(timezone.utc),
        severity="low",
        error_count=5,
        baseline=0.5,
        services={},
        summary="retry test",
        webhook_status="pending",
        dedup_key="k",
        status="open",
        trigger_source="manual",
    )

    from app.config import Settings

    settings = Settings(
        openai_api_key="sk-test000000000000000000000000000000000000000000",
        webhook_url="https://example.com/hook",
        webhook_max_retries=3,
        webhook_retry_backoff_seconds=0,
    )
    status = dispatch_webhook(alert, settings=settings)
    assert mock_post.call_count == 3
    assert status.startswith("failed:")
