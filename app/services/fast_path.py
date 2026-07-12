"""Fast-path spike detection (60s window, no AI)."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.services.baselines import get_effective_baseline
from app.services.metrics import aggregate_window_summary


@dataclass
class FastPathResult:
    spike_detected: bool
    window_start: datetime
    window_end: datetime
    service: str | None
    error_count: int
    baseline: float
    error_rate: float
    severity: str
    summary: str
    services: dict


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def detect_fast_path_spike(
    db: Session,
    settings: Settings | None = None,
) -> FastPathResult:
    """Detect acute per-service spikes in a short sliding window without AI."""
    cfg = settings or get_settings()
    window_seconds = cfg.fast_path_window_seconds
    now = _utc_now()
    window_start = now - timedelta(seconds=window_seconds)
    window_end = now
    window_minutes = max(window_seconds / 60.0, 1 / 60.0)

    summary = aggregate_window_summary(db, window_start, window_end)
    service_counts: dict[str, int] = summary.get("service_counts", {})

    best_service: str | None = None
    best_count = 0
    best_rate = 0.0
    best_baseline = 0.0

    for service, count in service_counts.items():
        if count < cfg.fast_path_min_errors:
            continue
        baseline = get_effective_baseline(db, service, settings=cfg)
        rate = count / window_minutes
        if baseline > 0 and rate >= (cfg.fast_path_baseline_multiplier * baseline):
            if count > best_count:
                best_service = service
                best_count = count
                best_rate = rate
                best_baseline = baseline

    spike_detected = best_service is not None
    if spike_detected:
        summary_text = (
            f"Fast-path spike: {best_service} ({best_count} errors in {window_seconds}s, "
            f"rate {best_rate:.2f}/min vs baseline {best_baseline:.2f}/min)."
        )
        severity = "high"
    else:
        summary_text = f"No fast-path spike in last {window_seconds}s."
        severity = "low"

    return FastPathResult(
        spike_detected=spike_detected,
        window_start=window_start,
        window_end=window_end,
        service=best_service,
        error_count=best_count if spike_detected else summary["error_count"],
        baseline=best_baseline,
        error_rate=best_rate,
        severity=severity,
        summary=summary_text,
        services={**summary, "fast_path_service": best_service},
    )
