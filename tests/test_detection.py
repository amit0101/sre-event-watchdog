"""Spike detection tests."""

from datetime import datetime, timezone
from unittest.mock import patch

from app.schemas import LogEventCreate, LogLevel
from app.services.baselines import update_service_baselines
from app.services.detection import detect_spike
from app.services.ingestion import ingest_batch, ingest_jsonl


def _errors(service: str, count: int) -> list[LogEventCreate]:
    return [
        LogEventCreate(
            timestamp=datetime.now(timezone.utc),
            level=LogLevel.ERROR,
            service=service,
            message=f"error burst {i}",
        )
        for i in range(count)
    ]


def test_no_spike_on_normal_logs(db):
    normal = """{"timestamp":"2026-07-12T10:00:00Z","level":"INFO","service":"a","message":"ok"}
{"timestamp":"2026-07-12T10:01:00Z","level":"INFO","service":"a","message":"ok2"}"""
    ingest_jsonl(db, normal)
    result = detect_spike(db, window_minutes=5)
    assert result.spike_detected is False


def test_spike_detected_with_error_burst(db):
    ingest_batch(db, _errors("payment-service", 15))
    update_service_baselines(db)
    result = detect_spike(db, window_minutes=5)
    assert result.spike_detected is True
    assert "payment-service" in result.spiking_services
    assert result.error_count >= 15


@patch("app.services.analysis.analyze_with_ai")
def test_analyze_creates_alert_on_spike(mock_ai, client):
    from app.schemas import AIAnalysisResult
    from datetime import datetime, timezone

    mock_ai.return_value = (
        AIAnalysisResult(
            is_anomaly=True,
            severity="high",
            likely_cause="Payment service timeouts during spike window",
            confidence=0.9,
        ),
        "openai",
    )

    payload = [
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "ERROR",
            "service": "payment-service",
            "message": f"timeout {i}",
        }
        for i in range(15)
    ]
    client.post("/logs/ingest/batch", json=payload)
    response = client.post("/analyze", json={"window_minutes": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["spike_detected"] is True
    assert body["alert"] is not None
    assert body["alert"]["severity"] == "high"

    alerts = client.get("/alerts").json()
    assert alerts["total"] >= 1
