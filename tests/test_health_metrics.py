"""Health score and service metrics API tests."""

from datetime import datetime, timezone

from app.services.ingestion import ingest_batch
from app.schemas import LogEventCreate, LogLevel


def _error_event(msg: str, service: str = "api-gateway") -> LogEventCreate:
    return LogEventCreate(
        timestamp=datetime.now(timezone.utc),
        level=LogLevel.ERROR,
        service=service,
        message=msg,
    )


def test_health_score_endpoint(client):
    events = [_error_event(f"error {i}") for i in range(5)]
    client.post("/logs/ingest/batch", json=[e.model_dump(mode="json") for e in events])

    res = client.get("/metrics/health?window_minutes=60")
    assert res.status_code == 200
    body = res.json()
    assert "score" in body
    assert body["status"] in {"healthy", "degraded", "critical"}
    assert body["total_errors"] >= 5


def test_service_metrics_endpoint(client):
    events = [
        _error_event("a", "auth-service"),
        _error_event("b", "auth-service"),
        _error_event("c", "payment-service"),
    ]
    client.post("/logs/ingest/batch", json=[e.model_dump(mode="json") for e in events])

    res = client.get("/metrics/services?window_minutes=60")
    assert res.status_code == 200
    body = res.json()
    assert body["total_errors"] == 3
    services = {s["service"]: s["error_count"] for s in body["services"]}
    assert services["auth-service"] == 2
    assert services["payment-service"] == 1


def test_ready_includes_scheduler(client):
    res = client.get("/ready")
    assert res.status_code == 200
    body = res.json()
    assert body["scheduler"] == "stopped"
