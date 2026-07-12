"""Rule-based spike detection with per-service EWMA baselines."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.services.baselines import get_effective_baseline, service_spike_threshold
from app.services.metrics import aggregate_window_summary, compute_rolling_baseline
from app.services.trends import record_window_evaluation


@dataclass
class SpikeResult:
    spike_detected: bool
    window_start: datetime
    window_end: datetime
    error_count: int
    baseline: float
    error_rate: float
    severity: str
    summary: str
    services: dict
    spiking_services: list[str] = field(default_factory=list)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _severity_from_rate(error_rate: float, baseline: float) -> str:
    if baseline <= 0:
        return "high" if error_rate >= 5 else "medium"
    ratio = error_rate / baseline
    if ratio >= 4 or error_rate >= 10:
        return "high"
    if ratio >= 2 or error_rate >= 5:
        return "medium"
    return "low"


def detect_spike(
    db: Session,
    window_minutes: int | None = None,
    settings: Settings | None = None,
) -> SpikeResult:
    """Detect per-service error-rate spikes against EWMA baselines."""
    cfg = settings or get_settings()
    window = window_minutes or cfg.detection_window_minutes
    now = _utc_now()
    window_start = now - timedelta(minutes=window)
    window_end = now

    summary = aggregate_window_summary(db, window_start, window_end)
    error_count = summary["error_count"]
    global_baseline = compute_rolling_baseline(db, lookback_minutes=max(window * 6, 30))
    error_rate = round(error_count / max(window, 1), 4)

    service_counts: dict[str, int] = summary.get("service_counts", {})
    spiking_services: list[str] = []
    per_service_details: dict[str, dict] = {}

    for service, count in service_counts.items():
        svc_rate = round(count / max(window, 1), 4)
        svc_baseline = get_effective_baseline(db, service, settings=cfg)
        threshold = service_spike_threshold(svc_baseline, settings=cfg)
        spike_by_baseline = svc_baseline > 0 and svc_rate > (cfg.spike_multiplier * svc_baseline)
        spike_by_threshold = count >= threshold
        is_spike = spike_by_baseline or spike_by_threshold
        per_service_details[service] = {
            "error_count": count,
            "error_rate": svc_rate,
            "baseline_ewma": svc_baseline,
            "threshold": threshold,
            "spike": is_spike,
        }
        if is_spike:
            spiking_services.append(service)

    spike_detected = len(spiking_services) > 0
    baseline = global_baseline
    severity = _severity_from_rate(error_rate, baseline)

    if spiking_services:
        worst = max(
            spiking_services,
            key=lambda s: per_service_details[s]["error_rate"],
        )
        severity = _severity_from_rate(
            per_service_details[worst]["error_rate"],
            per_service_details[worst]["baseline_ewma"],
        )

    if spike_detected:
        rule_summary = (
            f"Per-service spike detected: {', '.join(spiking_services)} "
            f"({error_count} total errors in {window}m, global baseline {global_baseline}/min)."
        )
    else:
        rule_summary = f"No per-service spike in {window}m window."

    enriched_summary = {**summary, "per_service": per_service_details, "spiking_services": spiking_services}

    record_window_evaluation(db, window_start, window_end, window)

    return SpikeResult(
        spike_detected=spike_detected,
        window_start=window_start,
        window_end=window_end,
        error_count=error_count,
        baseline=baseline,
        error_rate=error_rate,
        severity=severity,
        summary=rule_summary,
        services=enriched_summary,
        spiking_services=spiking_services,
    )
