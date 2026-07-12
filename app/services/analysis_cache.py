"""In-memory OpenAI analysis cache and fallback usage metrics."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.schemas import AIAnalysisResult

logger = logging.getLogger(__name__)

_cache: dict[str, tuple[AIAnalysisResult, str, datetime]] = {}
_fallback_count = 0
_cache_hits = 0


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def build_cache_key(context: dict[str, Any]) -> str:
    primary = context.get("primary_service") or ""
    if not primary:
        services = context.get("service_counts") or {}
        if services:
            primary = max(services, key=services.get)
    templates = context.get("top_templates") or context.get("top_messages") or []
    template_ids = sorted(
        entry.get("template_id", "") for entry in templates if entry.get("template_id")
    )
    bucket = int(context.get("error_count", 0)) // 5
    payload = {"service": primary, "templates": template_ids, "bucket": bucket}
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def get_cached_analysis(
    context: dict[str, Any],
    ttl_seconds: int,
) -> tuple[AIAnalysisResult, str] | None:
    global _cache_hits
    key = build_cache_key(context)
    entry = _cache.get(key)
    if entry is None:
        return None
    result, source, cached_at = entry
    if _utc_now() - cached_at > timedelta(seconds=ttl_seconds):
        _cache.pop(key, None)
        return None
    _cache_hits += 1
    logger.debug("Analysis cache hit for key=%s", key)
    return result, source


def set_cached_analysis(
    context: dict[str, Any],
    result: AIAnalysisResult,
    source: str,
) -> None:
    key = build_cache_key(context)
    _cache[key] = (result, source, _utc_now())


def record_fallback_usage() -> None:
    global _fallback_count
    _fallback_count += 1
    logger.info("AI fallback used (total=%s)", _fallback_count)


def get_guardrail_metrics() -> dict[str, int]:
    return {
        "analysis_cache_entries": len(_cache),
        "analysis_cache_hits": _cache_hits,
        "ai_fallback_count": _fallback_count,
    }


def truncate_context_for_ai(context: dict[str, Any], max_chars: int = 8000) -> dict[str, Any]:
    """Cap AI payload size by trimming low-value fields."""
    trimmed = dict(context)
    samples = list(trimmed.get("samples") or [])[:5]
    for sample in samples:
        if isinstance(sample.get("message"), str) and len(sample["message"]) > 200:
            sample["message"] = sample["message"][:200] + "..."
    trimmed["samples"] = samples

    templates = list(trimmed.get("top_templates") or trimmed.get("top_messages") or [])[:3]
    trimmed["top_templates"] = templates
    trimmed["top_messages"] = templates

    trends = trimmed.get("trends_by_service")
    if isinstance(trends, dict) and len(trends) > 3:
        keep = list(trends.keys())[:3]
        trimmed["trends_by_service"] = {k: trends[k] for k in keep}

    serialized = json.dumps(trimmed, default=str)
    if len(serialized) <= max_chars:
        return trimmed

    trimmed.pop("samples", None)
    trimmed.pop("trends_by_service", None)
    return trimmed
