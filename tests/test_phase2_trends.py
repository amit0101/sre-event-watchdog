"""Phase 2 trend context and window history tests."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.repositories import window_history as window_repo
from app.schemas import LogEventCreate, LogLevel
from app.services.detection import detect_spike
from app.services.ingestion import ingest_batch
from app.services.trends import build_ai_trend_payload, build_trend_context, record_window_evaluation


def _error(service: str, minutes_ago: int = 0, msg: str = "fail") -> LogEventCreate:
    return LogEventCreate(
        timestamp=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
        level=LogLevel.ERROR,
        service=service,
        message=msg,
    )


def test_window_history_recorded_on_every_evaluation(db):
    ingest_batch(db, [_error("api-gateway")])
    detect_spike(db, window_minutes=5)
    rows = window_repo.get_recent_windows(db, "api-gateway", limit=5)
    assert len(rows) >= 1
    assert rows[0].error_count >= 1


def test_trend_context_detects_escalation(db):
    now = datetime.now(timezone.utc)
    window_minutes = 5

    for i, errors in enumerate([4, 9, 18], start=0):
        start = now - timedelta(minutes=window_minutes * (3 - i))
        window_repo.upsert_window(
            db,
            window_start=start,
            window_end=start + timedelta(minutes=window_minutes),
            service="payment-service",
            error_count=errors,
            warn_count=2,
            info_count=10,
        )

    trend = build_trend_context(
        db,
        "payment-service",
        {"error_count": 18, "warn_count": 3, "info_count": 8},
        window_minutes=window_minutes,
        window_end=now,
    )
    assert trend["trend"]["window_current"]["error_count"] == 18
    assert trend["trend"]["window_minus_1"]["error_count"] == 9
    assert trend["escalating"] is True
    assert trend["rate_of_change_pct"] > 0


def test_ai_context_includes_trend(db):
    now = datetime.now(timezone.utc)
    window_minutes = 5
    for i, errors in enumerate([3, 8], start=0):
        start = now - timedelta(minutes=window_minutes * (2 - i))
        window_repo.upsert_window(
            db,
            window_start=start,
            window_end=start + timedelta(minutes=window_minutes),
            service="payment-service",
            error_count=errors,
            warn_count=1,
            info_count=5,
        )

    ingest_batch(db, [_error("payment-service") for _ in range(15)])
    spike = detect_spike(db, window_minutes=window_minutes)
    payload = build_ai_trend_payload(
        db,
        spike.spiking_services,
        spike.window_start,
        spike.window_end,
        window_minutes,
    )
    assert "trend" in payload
    assert "rate_of_change_pct" in payload
    assert payload["trend"]["window_current"]["error_count"] >= 15


@patch("app.services.analysis.analyze_with_ai")
def test_analyze_passes_trend_to_ai(mock_ai, client):
    from app.schemas import AIAnalysisResult

    mock_ai.return_value = (
        AIAnalysisResult(
            is_anomaly=True,
            severity="high",
            likely_cause="Escalating error trend across windows in payment-service",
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

    ai_context = mock_ai.call_args[0][0]
    assert "trend" in ai_context
    assert "rate_of_change_pct" in ai_context
    assert "escalat" in response.json()["alert"]["likely_cause"].lower() or "escalat" in response.json()["alert"]["summary"].lower()
