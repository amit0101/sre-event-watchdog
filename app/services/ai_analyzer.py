"""OpenAI-powered incident analysis with strict JSON and fallback."""

import json
import logging
import re
from typing import Any

from app.services.analysis_cache import (
    get_cached_analysis,
    record_fallback_usage,
    set_cached_analysis,
    truncate_context_for_ai,
)

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError

from app.config import Settings, get_settings
from app.schemas import AIAnalysisResult

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an SRE incident analyst. Given aggregated error metrics for a time window,
decide if this represents a true production anomaly.

You will receive trend data across recent windows. Use the trend to distinguish a recovering
blip from an escalating incident. Weight rate_of_change_pct and whether errors are still
climbing when deciding is_anomaly and severity.

When correlated_services are present, name the suspected root-cause service in likely_cause.
Lower confidence when correlation_ambiguous is true.

Respond with ONLY a JSON object using exactly these keys and types:
{
  "is_anomaly": <boolean>,
  "severity": "low" | "medium" | "high",
  "likely_cause": <string, one concise sentence>,
  "confidence": <number between 0.0 and 1.0>
}

Rules:
- severity must be lowercase: low, medium, or high
- likely_cause must reference the dominant service/template pattern when possible
- If trend shows escalation (errors climbing across windows), mention escalation in likely_cause
- If trend shows recovery (errors declining), lower severity and consider is_anomaly=false
- confidence reflects certainty given the aggregated data only
"""


def _build_user_prompt(context: dict[str, Any]) -> str:
    payload = {
        "error_count": context.get("error_count"),
        "baseline_per_minute": context.get("baseline"),
        "error_rate_per_minute": context.get("error_rate"),
        "service_counts": context.get("service_counts", {}),
        "top_messages": context.get("top_messages", context.get("top_templates", [])),
        "top_templates": context.get("top_templates", context.get("top_messages", [])),
        "sample_errors": context.get("samples", []),
        "trend": context.get("trend"),
        "rate_of_change_pct": context.get("rate_of_change_pct"),
        "escalating": context.get("escalating"),
        "recovering": context.get("recovering"),
        "primary_service": context.get("primary_service"),
        "trends_by_service": context.get("trends_by_service"),
        "correlated_services": context.get("correlated_services", []),
        "suspected_root_cause": context.get("suspected_root_cause"),
        "correlation_ambiguous": context.get("correlation_ambiguous"),
        "avg_latency_ms": context.get("avg_latency_ms"),
        "p95_latency_ms": context.get("p95_latency_ms"),
        "status_code_breakdown": context.get("status_code_breakdown", {}),
        "latency_spike_services": context.get("latency_spike_services", []),
    }
    return "Analyze this error window:\n" + json.dumps(payload, indent=2)


def _normalize_parsed(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize LLM JSON to match AIAnalysisResult schema."""
    severity = str(data.get("severity", "medium")).lower().strip()
    if severity not in {"low", "medium", "high"}:
        severity = "medium"
    confidence = data.get("confidence", 0.5)
    try:
        confidence = float(confidence)
    except (TypeError, ValueError):
        confidence = 0.5
    confidence = max(0.0, min(1.0, confidence))
    return {
        "is_anomaly": bool(data.get("is_anomaly", True)),
        "severity": severity,
        "likely_cause": str(data.get("likely_cause", "Elevated error rate detected")).strip(),
        "confidence": confidence,
    }


def _fallback_analysis(context: dict[str, Any]) -> AIAnalysisResult:
    """Rule-based fallback when OpenAI is unavailable."""
    error_count = context.get("error_count", 0)
    baseline = context.get("baseline", 0.0)
    top_templates = context.get("top_templates") or context.get("top_messages", [])
    if top_templates:
        top_entry = top_templates[0]
        top_msg = top_entry.get("example") or top_entry.get("pattern") or top_entry.get("message", "")
    else:
        top_msg = "unknown error pattern"
    severity = "high" if error_count >= 20 else "medium" if error_count >= 10 else "low"
    return AIAnalysisResult(
        is_anomaly=True,
        severity=severity,
        likely_cause=(
            f"Elevated ERROR volume ({error_count} events vs baseline {baseline}/min). "
            f"Most frequent: {top_msg}"
        ),
        confidence=0.55,
    )


def analyze_with_ai(
    context: dict[str, Any],
    settings: Settings | None = None,
    max_retries: int = 2,
) -> tuple[AIAnalysisResult, str]:
    """Call OpenAI Chat Completions JSON mode; return result and source tag."""
    cfg = settings or get_settings()
    context = truncate_context_for_ai(context, max_chars=cfg.analysis_payload_max_chars)

    cached = get_cached_analysis(context, cfg.analysis_cache_ttl_seconds)
    if cached is not None:
        return cached

    client = OpenAI(api_key=cfg.openai_api_key, timeout=cfg.openai_timeout_seconds)

    user_prompt = _build_user_prompt(context)
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=cfg.openai_model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
                max_tokens=300,
            )
            raw = response.choices[0].message.content or "{}"
            # Strip markdown fences if model adds them despite JSON mode.
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
            parsed = _normalize_parsed(json.loads(raw))
            result = AIAnalysisResult.model_validate(parsed)
            logger.info(
                "OpenAI analysis succeeded (model=%s, severity=%s, confidence=%.2f)",
                cfg.openai_model,
                result.severity,
                result.confidence,
            )
            set_cached_analysis(context, result, "openai")
            return result, "openai"
        except (APIError, APITimeoutError, APIConnectionError, RateLimitError, json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            logger.warning("OpenAI analysis attempt %s failed: %s", attempt + 1, exc)

    logger.error("OpenAI analysis exhausted retries, using fallback: %s", last_error)
    record_fallback_usage()
    fallback = _fallback_analysis(context)
    return fallback, "fallback"
