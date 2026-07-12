"""Webhook dispatch tests."""

from datetime import datetime, timezone

from app.models import Alert
from app.services.alerting import build_webhook_payload, dispatch_webhook


def test_build_webhook_payload():
    alert = Alert(
        id=1,
        window_start=datetime.now(timezone.utc),
        window_end=datetime.now(timezone.utc),
        severity="high",
        error_count=20,
        baseline=1.5,
        services={"service_counts": {"api": 10}},
        summary="Spike detected",
        webhook_status="pending",
        likely_cause="timeouts",
        dedup_key="abc",
        status="open",
        trigger_source="manual",
    )
    payload = build_webhook_payload(alert)
    assert payload.alert_id == 1
    assert payload.severity == "high"
    assert payload.likely_cause == "timeouts"


def test_mock_webhook_in_process_delivery():
    from app.api.webhook import _received, record_webhook_payload

    _received.clear()
    alert = Alert(
        id=99,
        window_start=datetime.now(timezone.utc),
        window_end=datetime.now(timezone.utc),
        severity="medium",
        error_count=12,
        baseline=1.0,
        services={},
        summary="test",
        webhook_status="pending",
        dedup_key="x",
        status="open",
        trigger_source="manual",
    )
    status = dispatch_webhook(alert)
    assert status == "delivered"
    assert len(_received) == 1
    assert _received[0]["alert_id"] == 99


def test_mock_webhook_endpoint(client):
    payload = {
        "alert_id": 42,
        "severity": "low",
        "summary": "test alert",
        "error_count": 3,
        "baseline": 0.5,
        "window_start": datetime.now(timezone.utc).isoformat(),
        "window_end": datetime.now(timezone.utc).isoformat(),
        "services": {},
    }
    res = client.post("/mock-webhook", json=payload)
    assert res.status_code == 200
    assert res.json()["received"] is True

    received = client.get("/mock-webhook/received").json()
    assert any(r["alert_id"] == 42 for r in received)
