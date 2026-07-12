"""Alert deduplication tests."""

from unittest.mock import patch

from app.services.dedup import compute_dedup_key
from app.services.detection import detect_spike
from app.services.ingestion import ingest_jsonl


def test_dedup_key_stable_for_same_spike(db, spike_logs_jsonl):
    ingest_jsonl(db, spike_logs_jsonl)
    spike1 = detect_spike(db, window_minutes=5)
    spike2 = detect_spike(db, window_minutes=5)
    assert compute_dedup_key(spike1) == compute_dedup_key(spike2)


@patch("app.services.analysis.analyze_with_ai")
def test_duplicate_analyze_suppressed(mock_ai, client):
    from app.schemas import AIAnalysisResult
    from datetime import datetime, timezone

    mock_ai.return_value = (
        AIAnalysisResult(
            is_anomaly=True,
            severity="high",
            likely_cause="Repeated failures",
            confidence=0.9,
        ),
        "openai",
    )

    payload = [
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "ERROR",
            "service": "payment-service",
            "message": f"burst {i}",
        }
        for i in range(15)
    ]
    client.post("/logs/ingest/batch", json=payload)
    first = client.post("/analyze", json={"window_minutes": 5}).json()
    second = client.post("/analyze", json={"window_minutes": 5}).json()

    assert first["spike_detected"] is True
    assert first["alert"] is not None
    assert second["spike_detected"] is True
    assert "duplicate" in second["message"].lower()
    assert second["alert"]["id"] == first["alert"]["id"]

    alerts = client.get("/alerts").json()
    assert alerts["total"] == 1
