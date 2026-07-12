"""Extended ingest API tests: raw body, size limit, optional auth."""

from datetime import datetime, timezone

from app.config import get_settings


def test_ingest_raw_jsonl(client, spike_logs_jsonl):
    res = client.post(
        "/logs/ingest/raw",
        content=spike_logs_jsonl,
        headers={"Content-Type": "application/x-ndjson"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ingested"] > 0


def test_ingest_size_limit_rejected(client, monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("INGEST_MAX_BYTES", "10")
    get_settings.cache_clear()

    app = __import__("app.main", fromlist=["create_app"]).create_app()
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        res = c.post(
            "/logs/ingest/raw",
            content='{"timestamp":"2026-07-12T10:00:00Z","level":"INFO","service":"a","message":"hello world"}',
            headers={"Content-Type": "application/x-ndjson"},
        )
        assert res.status_code == 413


def test_ingest_auth_optional_by_default(client, spike_logs_jsonl):
    res = client.post(
        "/logs/ingest/raw",
        content='{"timestamp":"2026-07-12T10:00:00Z","level":"INFO","service":"a","message":"ok"}',
        headers={"Content-Type": "text/plain"},
    )
    assert res.status_code == 200


def test_ingest_auth_enforced_when_configured(client, monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("INGEST_API_KEY", "secret-key")
    get_settings.cache_clear()

    app = __import__("app.main", fromlist=["create_app"]).create_app()
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        denied = c.post(
            "/logs/ingest/raw",
            content='{"timestamp":"2026-07-12T10:00:00Z","level":"INFO","service":"a","message":"ok"}',
            headers={"Content-Type": "text/plain"},
        )
        assert denied.status_code == 401

        allowed = c.post(
            "/logs/ingest/raw",
            content='{"timestamp":"2026-07-12T10:00:00Z","level":"INFO","service":"a","message":"ok"}',
            headers={"Content-Type": "text/plain", "X-API-Key": "secret-key"},
        )
        assert allowed.status_code == 200


def test_stream_analyze_triggered_on_error_ingest(client, spike_logs_jsonl, monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ANALYZE_ON_INGEST", "true")
    get_settings.cache_clear()

    app = __import__("app.main", fromlist=["create_app"]).create_app()
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        with __import__("unittest.mock", fromlist=["patch"]).patch(
            "app.api.ingest.run_analysis_pipeline"
        ) as mock_pipeline:
            from app.schemas import AnalyzeResponse

            mock_pipeline.return_value = __import__(
                "app.services.analysis", fromlist=["AnalysisResult"]
            ).AnalysisResult(
                response=AnalyzeResponse(spike_detected=True, alert=None, message="stream ok"),
                created=False,
            )
            res = c.post(
                "/logs/ingest/raw",
                content=spike_logs_jsonl,
                headers={"Content-Type": "application/x-ndjson"},
            )
            assert res.status_code == 200
            body = res.json()
            assert body["analyze_triggered"] is True
            assert body["analyze_message"] == "stream ok"
