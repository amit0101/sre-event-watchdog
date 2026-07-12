"""AI analyzer unit tests."""

import json
from unittest.mock import MagicMock, patch

import pytest

from app.schemas import AIAnalysisResult
from app.services.ai_analyzer import _fallback_analysis, _normalize_parsed, analyze_with_ai


def test_normalize_parsed_fixes_severity_case():
    result = _normalize_parsed(
        {"is_anomaly": True, "severity": "HIGH", "likely_cause": "DB timeouts", "confidence": 0.88}
    )
    assert result["severity"] == "high"
    assert result["confidence"] == 0.88


def test_fallback_analysis_returns_valid_result():
    ctx = {
        "error_count": 15,
        "baseline": 1.2,
        "top_messages": [{"message": "timeout", "count": 5}],
    }
    result = _fallback_analysis(ctx)
    assert result.is_anomaly is True
    assert result.severity == "medium"
    assert "timeout" in result.likely_cause


@patch("app.services.ai_analyzer.OpenAI")
def test_analyze_with_ai_openai_success(mock_openai_cls):
    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content=json.dumps({
            "is_anomaly": True,
            "severity": "high",
            "likely_cause": "Payment service outage",
            "confidence": 0.91,
        })))]
    )

    result, source = analyze_with_ai({"error_count": 20, "baseline": 1.0, "top_messages": [], "samples": []})
    assert source == "openai"
    assert result.severity == "high"
    assert result.confidence == 0.91


@patch("app.services.ai_analyzer.OpenAI")
def test_analyze_with_ai_falls_back_on_api_error(mock_openai_cls):
    from openai import AuthenticationError

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.side_effect = AuthenticationError(
        "bad key", response=MagicMock(status_code=401), body=None
    )

    result, source = analyze_with_ai(
        {"error_count": 12, "baseline": 1.0, "top_messages": [{"message": "err", "count": 3}], "samples": []}
    )
    assert source == "fallback"
    assert isinstance(result, AIAnalysisResult)
