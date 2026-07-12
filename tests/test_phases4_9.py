"""Phases 4–9 detection enhancement tests."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.schemas import AIAnalysisResult, LogEventCreate, LogLevel
from app.services.analysis import run_analysis_pipeline, run_fast_path_pipeline
from app.services.analysis_cache import build_cache_key, get_cached_analysis, set_cached_analysis
from app.services.correlation import build_correlation_context
from app.services.ensemble import compute_needs_review
from app.services.fast_path import detect_fast_path_spike
from app.services.features import build_feature_aggregates
from app.services.ingestion import ingest_batch


def _error(
    service: str,
    *,
    minutes_ago: float = 0,
    message: str = "failure",
    latency_ms: int | None = 1200,
    http_status: int | None = 500,
) -> LogEventCreate:
    return LogEventCreate(
        timestamp=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
        level=LogLevel.ERROR,
        service=service,
        message=message,
        latency_ms=latency_ms,
        http_status=http_status,
    )


def test_correlation_detects_upstream_service(db):
    now = datetime.now(timezone.utc)
    ingest_batch(
        db,
        [
            _error("auth-service", minutes_ago=4.5, message="JWT validation failed"),
            _error("auth-service", minutes_ago=4.4, message="JWT validation failed"),
            _error("payment-service", minutes_ago=3.5, message="payment timeout"),
            _error("payment-service", minutes_ago=3.4, message="payment timeout"),
            _error("payment-service", minutes_ago=3.3, message="payment timeout"),
        ],
    )
    window_end = now
    window_start = now - timedelta(minutes=5)
    ctx = build_correlation_context(
        db,
        ["payment-service"],
        window_start,
        window_end,
        window_minutes=5,
    )
    assert len(ctx["correlated_services"]) >= 1
    assert ctx["correlated_services"][0]["suspected_root_cause"] in {"auth-service", "payment-service"}


@patch("app.services.analysis.analyze_with_ai")
def test_analyze_includes_correlated_services(mock_ai, client):
    mock_ai.return_value = (
        AIAnalysisResult(
            is_anomaly=True,
            severity="high",
            likely_cause="auth-service JWT failures cascading to payment-service",
            confidence=0.88,
        ),
        "openai",
    )
    now = datetime.now(timezone.utc).isoformat()
    payload = []
    for i in range(8):
        payload.append(
            {
                "timestamp": now,
                "level": "ERROR",
                "service": "auth-service",
                "message": f"JWT failed {i}",
            }
        )
    for i in range(12):
        payload.append(
            {
                "timestamp": now,
                "level": "ERROR",
                "service": "payment-service",
                "message": f"timeout {i}",
            }
        )
    client.post("/logs/ingest/batch", json=payload)
    client.post("/analyze", json={"window_minutes": 5})
    ai_context = mock_ai.call_args[0][0]
    assert "correlated_services" in ai_context


def test_fast_path_detects_acute_spike(db):
    ingest_batch(db, [_error("payment-service", message=f"acute {i}") for i in range(6)])
    result = detect_fast_path_spike(db)
    assert result.spike_detected is True
    assert result.service == "payment-service"


@patch("app.services.analysis.analyze_with_ai")
def test_fast_path_creates_alert_without_ai(mock_ai, db):
    ingest_batch(db, [_error("payment-service", message=f"acute {i}") for i in range(6)])
    result = run_fast_path_pipeline(db)
    assert result.created is True
    assert result.response.alert is not None
    assert result.response.alert.ai_source == "fast_path"
    mock_ai.assert_not_called()


def test_feature_aggregates_include_latency_and_status(db):
    ingest_batch(
        db,
        [
            _error("payment-service", latency_ms=5000, http_status=503),
            _error("payment-service", latency_ms=4500, http_status=504),
        ],
    )
    now = datetime.now(timezone.utc)
    features = build_feature_aggregates(db, now - timedelta(minutes=5), now, ["payment-service"])
    assert features["p95_latency_ms"] >= 4500
    assert features["status_code_breakdown"]


def test_needs_review_when_severities_far_apart():
    assert compute_needs_review("low", "high") is True
    assert compute_needs_review("medium", "high") is False


@patch("app.services.analysis.analyze_with_ai")
def test_webhook_includes_needs_review(mock_ai, client):
    mock_ai.return_value = (
        AIAnalysisResult(
            is_anomaly=True,
            severity="low",
            likely_cause="Minor blip",
            confidence=0.6,
        ),
        "openai",
    )
    now = datetime.now(timezone.utc).isoformat()
    payload = [
        {
            "timestamp": now,
            "level": "ERROR",
            "service": "payment-service",
            "message": f"err {i}",
        }
        for i in range(15)
    ]
    client.post("/logs/ingest/batch", json=payload)
    client.post("/analyze", json={"window_minutes": 5})
    webhook = client.get("/mock-webhook/received").json()
    assert webhook[-1].get("needs_review") is True


def test_resolution_api_and_quality_report(client):
    now = datetime.now(timezone.utc).isoformat()
    payload = [
        {
            "timestamp": now,
            "level": "ERROR",
            "service": "payment-service",
            "message": f"err {i}",
        }
        for i in range(15)
    ]
    with patch("app.services.analysis.analyze_with_ai") as mock_ai:
        mock_ai.return_value = (
            AIAnalysisResult(
                is_anomaly=True,
                severity="high",
                likely_cause="Payment failures",
                confidence=0.9,
            ),
            "openai",
        )
        client.post("/logs/ingest/batch", json=payload)
        analyze = client.post("/analyze", json={"window_minutes": 5}).json()
    alert_id = analyze["alert"]["id"]

    resolve = client.patch(
        f"/alerts/{alert_id}/resolution",
        json={"resolution": "false_positive", "resolved_by": "sre@test"},
    )
    assert resolve.status_code == 200
    assert resolve.json()["resolution"] == "false_positive"

    report = client.get("/alerts/quality-report?days=7").json()
    assert report["false_positive_count"] >= 1
    assert "agreement_rate" in report


def test_analysis_cache_reuses_result():
    context = {
        "primary_service": "payment-service",
        "error_count": 12,
        "top_templates": [{"template_id": "abc123", "count": 5}],
    }
    result = AIAnalysisResult(
        is_anomaly=True,
        severity="high",
        likely_cause="cached",
        confidence=0.9,
    )
    set_cached_analysis(context, result, "openai")
    cached = get_cached_analysis(context, ttl_seconds=600)
    assert cached is not None
    assert cached[0].likely_cause == "cached"
    assert build_cache_key(context) == build_cache_key(
        {
            "primary_service": "payment-service",
            "error_count": 13,
            "top_templates": [{"template_id": "abc123"}],
        }
    )


@patch("app.services.ai_analyzer.OpenAI")
def test_ai_payload_truncation(mock_openai):
    from app.services.ai_analyzer import analyze_with_ai

    mock_client = mock_openai.return_value
    mock_client.chat.completions.create.return_value.choices = [
        type("Choice", (), {"message": type("Msg", (), {"content": '{"is_anomaly":true,"severity":"high","likely_cause":"ok","confidence":0.8}'})()})()
    ]

    huge_context = {
        "error_count": 100,
        "baseline": 1.0,
        "service_counts": {"payment-service": 100},
        "top_templates": [{"template_id": f"t{i}", "count": i} for i in range(20)],
        "samples": [{"message": "x" * 500, "service": "payment-service"} for _ in range(50)],
    }
    analyze_with_ai(huge_context)
    prompt = mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert len(prompt) < 20000
