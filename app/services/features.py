"""Latency and HTTP status aggregates for detection and AI context."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LogEvent


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _percentile(values: list[int], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(int(len(ordered) * pct / 100.0), len(ordered) - 1)
    return float(ordered[idx])


def _latency_values(
    db: Session,
    service: str | None,
    window_start: datetime,
    window_end: datetime,
    level: str = "ERROR",
) -> list[int]:
    stmt = select(LogEvent.latency_ms).where(
        LogEvent.level == level,
        LogEvent.latency_ms.isnot(None),
        LogEvent.timestamp >= window_start,
        LogEvent.timestamp < window_end,
    )
    if service:
        stmt = stmt.where(LogEvent.service == service)
    return [v for v in db.execute(stmt).scalars().all() if v is not None]


def compute_latency_baseline(
    db: Session,
    service: str,
    lookback_minutes: int = 60,
) -> float:
    """Rolling p95 latency baseline for a service's ERROR events."""
    now = _utc_now()
    start = now - timedelta(minutes=lookback_minutes)
    values = _latency_values(db, service, start, now)
    return _percentile(values, 95)


def build_feature_aggregates(
    db: Session,
    window_start: datetime,
    window_end: datetime,
    services: list[str] | None = None,
) -> dict:
    """Build latency/status aggregates for AI and rule severity bumps."""
    target_services = services or []
    all_values = _latency_values(db, None, window_start, window_end)
    avg_latency = round(sum(all_values) / len(all_values), 2) if all_values else 0.0
    p95_latency = round(_percentile(all_values, 95), 2)

    status_rows = db.execute(
        select(LogEvent.http_status, LogEvent.level)
        .where(
            LogEvent.timestamp >= window_start,
            LogEvent.timestamp < window_end,
            LogEvent.http_status.isnot(None),
        )
    ).all()
    status_breakdown: dict[str, int] = {}
    for status, level in status_rows:
        key = f"{status}:{level}"
        status_breakdown[key] = status_breakdown.get(key, 0) + 1

    per_service_latency: dict[str, dict] = {}
    latency_spike_services: list[str] = []
    for service in target_services:
        svc_values = _latency_values(db, service, window_start, window_end)
        svc_p95 = round(_percentile(svc_values, 95), 2)
        baseline_p95 = compute_latency_baseline(db, service)
        per_service_latency[service] = {
            "avg_latency_ms": round(sum(svc_values) / len(svc_values), 2) if svc_values else 0.0,
            "p95_latency_ms": svc_p95,
            "p95_baseline_ms": round(baseline_p95, 2),
            "latency_spike": baseline_p95 > 0 and svc_p95 > (2 * baseline_p95),
        }
        if per_service_latency[service]["latency_spike"]:
            latency_spike_services.append(service)

    return {
        "avg_latency_ms": avg_latency,
        "p95_latency_ms": p95_latency,
        "status_code_breakdown": status_breakdown,
        "per_service_latency": per_service_latency,
        "latency_spike_services": latency_spike_services,
    }


def bump_severity_for_latency(current: str, has_latency_spike: bool, has_errors: bool) -> str:
    """Bump severity one level when latency and errors are both elevated."""
    if not (has_latency_spike and has_errors):
        return current
    order = ["low", "medium", "high"]
    idx = order.index(current) if current in order else 1
    return order[min(idx + 1, len(order) - 1)]
