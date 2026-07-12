"""Full pipeline integration test."""

from unittest.mock import patch

from app.schemas import AIAnalysisResult


@patch("app.services.analysis.analyze_with_ai")
def test_full_pipeline_ingest_metrics_analyze_alert(mock_ai, client, spike_logs_jsonl):
    mock_ai.return_value = (
        AIAnalysisResult(
            is_anomaly=True,
            severity="high",
            likely_cause="Auth and payment services failing together",
            confidence=0.87,
        ),
        "openai",
    )

    ingest = client.post(
        "/logs/ingest",
        files={"file": ("spike.jsonl", spike_logs_jsonl.encode(), "application/jsonl")},
    )
    assert ingest.status_code == 200
    assert ingest.json()["ingested"] > 0

    metrics = client.get("/metrics/errors?window_minutes=60")
    assert metrics.status_code == 200
    assert metrics.json()["total_errors"] > 0

    health = client.get("/metrics/health")
    assert health.status_code == 200
    assert health.json()["score"] >= 0

    analyze = client.post("/analyze", json={"window_minutes": 5})
    assert analyze.status_code == 200
    body = analyze.json()
    assert body["spike_detected"] is True
    assert body["alert"]["severity"] == "high"
    assert body["alert"]["ai_source"] == "openai"

    alerts = client.get("/alerts")
    assert alerts.json()["total"] >= 1

    webhook = client.get("/mock-webhook/received")
    assert len(webhook.json()) >= 1
