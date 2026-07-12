"""End-to-end analysis pipeline: detect → AI → dedup → alert → webhook."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import Alert
from app.repositories import alerts as alert_repo
from app.schemas import AIAnalysisResult, AlertResponse, AnalyzeResponse
from app.services.ai_analyzer import analyze_with_ai
from app.services.alerting import dispatch_webhook
from app.services.correlation import build_correlation_context
from app.services.dedup import compute_dedup_key
from app.services.detection import SpikeResult, detect_spike
from app.services.ensemble import compute_needs_review, severities_agree
from app.services.fast_path import FastPathResult, detect_fast_path_spike
from app.services.features import build_feature_aggregates, bump_severity_for_latency
from app.services.trends import build_ai_trend_payload


@dataclass
class AnalysisResult:
    response: AnalyzeResponse
    created: bool


def _create_alert(
    db: Session,
    *,
    window_start,
    window_end,
    severity: str,
    error_count: int,
    baseline: float,
    services: dict,
    summary: str,
    likely_cause: str,
    confidence: float,
    ai_source: str,
    dedup_key: str,
    trigger_source: str,
    rule_severity: str,
    ai_severity: str | None = None,
    is_anomaly: bool = True,
    settings: Settings | None = None,
) -> Alert:
    cfg = settings or get_settings()
    ai_sev = ai_severity or severity
    alert = Alert(
        window_start=window_start,
        window_end=window_end,
        severity=severity,
        error_count=error_count,
        baseline=baseline,
        services=services,
        summary=summary,
        webhook_status="pending",
        is_anomaly=is_anomaly,
        likely_cause=likely_cause,
        confidence=confidence,
        ai_source=ai_source,
        dedup_key=dedup_key,
        status="open",
        trigger_source=trigger_source,
        rule_severity=rule_severity,
        ai_severity=ai_sev,
        agreement=severities_agree(rule_severity, ai_sev),
    )
    alert = alert_repo.create(db, alert)
    status = dispatch_webhook(alert, settings=cfg)
    return alert_repo.update_webhook_status(db, alert, status)


def _build_ai_context(
    db: Session,
    spike: SpikeResult,
    window: int,
    settings: Settings,
) -> dict:
    features = build_feature_aggregates(
        db,
        spike.window_start,
        spike.window_end,
        services=spike.spiking_services,
    )
    correlation = build_correlation_context(
        db,
        spike.spiking_services,
        spike.window_start,
        spike.window_end,
        window,
        settings=settings,
    )
    return {
        **spike.services,
        "baseline": spike.baseline,
        "error_rate": spike.error_rate,
        **build_ai_trend_payload(
            db,
            spike.spiking_services,
            spike.window_start,
            spike.window_end,
            window,
        ),
        **features,
        **correlation,
    }


def _apply_latency_severity_bump(spike: SpikeResult, features: dict) -> SpikeResult:
    latency_services = set(features.get("latency_spike_services", []))
    spiking = set(spike.spiking_services)
    if not latency_services.intersection(spiking):
        return spike
    bumped = bump_severity_for_latency(spike.severity, True, spike.error_count > 0)
    if bumped == spike.severity:
        return spike
    return SpikeResult(
        spike_detected=spike.spike_detected,
        window_start=spike.window_start,
        window_end=spike.window_end,
        error_count=spike.error_count,
        baseline=spike.baseline,
        error_rate=spike.error_rate,
        severity=bumped,
        summary=f"{spike.summary} Latency p95 elevated.",
        services=spike.services,
        spiking_services=spike.spiking_services,
    )


def run_analysis_pipeline(
    db: Session,
    window_minutes: int | None = None,
    trigger_source: str = "manual",
    settings: Settings | None = None,
) -> AnalysisResult:
    """Run full spike detection pipeline with dedup and optional alert creation."""
    cfg = settings or get_settings()
    window = window_minutes or cfg.detection_window_minutes
    spike = detect_spike(db, window_minutes=window, settings=cfg)

    if not spike.spike_detected:
        return AnalysisResult(
            response=AnalyzeResponse(
                spike_detected=False,
                alert=None,
                message="No spike detected in the analysis window.",
            ),
            created=False,
        )

    features = build_feature_aggregates(
        db,
        spike.window_start,
        spike.window_end,
        services=spike.spiking_services,
    )
    spike = _apply_latency_severity_bump(spike, features)

    dedup_key = compute_dedup_key(spike)
    existing = alert_repo.find_recent_by_dedup_key(
        db, dedup_key, within_minutes=cfg.alert_dedup_window_minutes
    )
    if existing is not None:
        return AnalysisResult(
            response=AnalyzeResponse(
                spike_detected=True,
                alert=AlertResponse.model_validate(existing),
                message="Spike detected; duplicate alert suppressed (existing open alert returned).",
            ),
            created=False,
        )

    ai_context = _build_ai_context(db, spike, window, cfg)
    ai_result, ai_source = analyze_with_ai(ai_context, settings=cfg)

    if not ai_result.is_anomaly:
        return AnalysisResult(
            response=AnalyzeResponse(
                spike_detected=True,
                alert=None,
                message="Spike flagged by rules but AI classified as non-anomaly.",
            ),
            created=False,
        )

    likely_cause = ai_result.likely_cause
    correlation = ai_context.get("correlated_services") or []
    suspected_root = ai_context.get("suspected_root_cause")
    if suspected_root and correlation:
        if suspected_root.lower() not in likely_cause.lower():
            likely_cause = f"{suspected_root}: {likely_cause}"
    if ai_context.get("correlation_ambiguous"):
        ai_result = AIAnalysisResult(
            is_anomaly=ai_result.is_anomaly,
            severity=ai_result.severity,
            likely_cause=likely_cause,
            confidence=min(ai_result.confidence, 0.75),
        )
    else:
        ai_result = AIAnalysisResult(
            is_anomaly=ai_result.is_anomaly,
            severity=ai_result.severity,
            likely_cause=likely_cause,
            confidence=ai_result.confidence,
        )

    summary = (
        f"{spike.summary} AI: {ai_result.likely_cause} "
        f"(confidence {ai_result.confidence:.2f})"
    )
    services_payload = {
        **spike.services,
        "needs_review": compute_needs_review(spike.severity, ai_result.severity),
        "correlated_services": correlation,
    }

    alert = _create_alert(
        db,
        window_start=spike.window_start,
        window_end=spike.window_end,
        severity=ai_result.severity,
        error_count=spike.error_count,
        baseline=spike.baseline,
        services=services_payload,
        summary=summary,
        likely_cause=ai_result.likely_cause,
        confidence=ai_result.confidence,
        ai_source=ai_source,
        dedup_key=dedup_key,
        trigger_source=trigger_source,
        rule_severity=spike.severity,
        ai_severity=ai_result.severity,
        settings=cfg,
    )

    return AnalysisResult(
        response=AnalyzeResponse(
            spike_detected=True,
            alert=AlertResponse.model_validate(alert),
            message="Spike detected; alert created and webhook dispatched.",
        ),
        created=True,
    )


def run_fast_path_pipeline(
    db: Session,
    trigger_source: str = "fast_path",
    settings: Settings | None = None,
) -> AnalysisResult:
    """Fast-path acute spike detection without AI."""
    cfg = settings or get_settings()
    fast = detect_fast_path_spike(db, settings=cfg)

    if not fast.spike_detected or not fast.service:
        return AnalysisResult(
            response=AnalyzeResponse(
                spike_detected=False,
                alert=None,
                message="No fast-path spike detected.",
            ),
            created=False,
        )

    dedup_key = compute_dedup_key(
        SpikeResult(
            spike_detected=True,
            window_start=fast.window_start,
            window_end=fast.window_end,
            error_count=fast.error_count,
            baseline=fast.baseline,
            error_rate=fast.error_rate,
            severity=fast.severity,
            summary=fast.summary,
            services=fast.services,
            spiking_services=[fast.service],
        )
    )
    existing = alert_repo.find_recent_by_dedup_key(
        db, dedup_key, within_minutes=cfg.alert_dedup_window_minutes
    )
    if existing is not None:
        return AnalysisResult(
            response=AnalyzeResponse(
                spike_detected=True,
                alert=AlertResponse.model_validate(existing),
                message="Fast-path spike detected; duplicate alert suppressed.",
            ),
            created=False,
        )

    likely_cause = (
        f"Acute error burst in {fast.service}: {fast.error_count} errors in "
        f"{cfg.fast_path_window_seconds}s (>= {cfg.fast_path_baseline_multiplier}x baseline)."
    )
    summary = f"{fast.summary} Fast-path alert (no AI)."

    alert = _create_alert(
        db,
        window_start=fast.window_start,
        window_end=fast.window_end,
        severity=fast.severity,
        error_count=fast.error_count,
        baseline=fast.baseline,
        services={**fast.services, "fast_path": True},
        summary=summary,
        likely_cause=likely_cause,
        confidence=0.9,
        ai_source="fast_path",
        dedup_key=dedup_key,
        trigger_source=trigger_source,
        rule_severity=fast.severity,
        ai_severity=fast.severity,
        settings=cfg,
    )

    return AnalysisResult(
        response=AnalyzeResponse(
            spike_detected=True,
            alert=AlertResponse.model_validate(alert),
            message="Fast-path spike detected; alert created without AI.",
        ),
        created=True,
    )
