"""Cross-service error spike correlation."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import LogEvent
from app.services.baselines import get_effective_baseline


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _service_error_count(
    db: Session,
    service: str,
    window_start: datetime,
    window_end: datetime,
) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(LogEvent)
            .where(
                LogEvent.service == service,
                LogEvent.level == "ERROR",
                LogEvent.timestamp >= window_start,
                LogEvent.timestamp < window_end,
            )
        )
        or 0
    )


def _earliest_error_time(
    db: Session,
    service: str,
    window_start: datetime,
    window_end: datetime,
) -> datetime | None:
    return db.scalar(
        select(func.min(LogEvent.timestamp)).where(
            LogEvent.service == service,
            LogEvent.level == "ERROR",
            LogEvent.timestamp >= window_start,
            LogEvent.timestamp < window_end,
        )
    )


def _services_with_errors(
    db: Session,
    window_start: datetime,
    window_end: datetime,
) -> list[str]:
    return list(
        db.execute(
            select(LogEvent.service)
            .where(
                LogEvent.level == "ERROR",
                LogEvent.timestamp >= window_start,
                LogEvent.timestamp < window_end,
            )
            .distinct()
        ).scalars().all()
    )


def _is_correlated_spike(
    db: Session,
    service: str,
    count: int,
    window_minutes: int,
    settings: Settings,
) -> bool:
    baseline = get_effective_baseline(db, service, settings=settings)
    rate = count / max(window_minutes, 1)
    return baseline > 0 and rate > (settings.correlation_baseline_multiplier * baseline)


def build_correlation_context(
    db: Session,
    primary_services: list[str],
    window_start: datetime,
    window_end: datetime,
    window_minutes: int,
    settings: Settings | None = None,
) -> dict:
    """
    Detect correlated service spikes in the current and preceding windows.

    Returns correlated_services with earliest-error ordering for suspected direction.
    """
    cfg = settings or get_settings()
    preceding_start = window_start - timedelta(minutes=window_minutes)
    correlated: list[dict] = []
    seen: set[str] = set()

    for primary in primary_services:
        for service in _services_with_errors(db, preceding_start, window_end):
            if service == primary or service in seen:
                continue
            current_count = _service_error_count(db, service, window_start, window_end)
            preceding_count = _service_error_count(db, service, preceding_start, window_start)
            total_count = current_count + preceding_count
            if total_count <= 0:
                continue
            if not (
                _is_correlated_spike(db, service, current_count, window_minutes, cfg)
                or _is_correlated_spike(db, service, preceding_count, window_minutes, cfg)
            ):
                continue

            primary_first = _earliest_error_time(db, primary, preceding_start, window_end)
            service_first = _earliest_error_time(db, service, preceding_start, window_end)
            if primary_first and service_first:
                if primary_first <= service_first:
                    direction = f"{primary} -> {service}"
                    suspected_root = primary
                else:
                    direction = f"{service} -> {primary}"
                    suspected_root = service
            else:
                direction = f"{primary} <-> {service}"
                suspected_root = primary

            correlated.append(
                {
                    "service": service,
                    "primary_service": primary,
                    "error_count": total_count,
                    "direction": direction,
                    "suspected_root_cause": suspected_root,
                }
            )
            seen.add(service)

    suspected_roots = list(dict.fromkeys(c["suspected_root_cause"] for c in correlated))
    return {
        "correlated_services": correlated,
        "suspected_root_cause": suspected_roots[0] if len(suspected_roots) == 1 else None,
        "correlation_ambiguous": len(suspected_roots) > 1,
    }
