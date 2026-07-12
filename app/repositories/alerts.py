"""Data access helpers for alerts."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def find_recent_by_dedup_key(
    db: Session,
    dedup_key: str,
    within_minutes: int,
) -> Alert | None:
    """Return a recent alert with the same dedup key, if any."""
    cutoff = _utc_now() - timedelta(minutes=within_minutes)
    return db.execute(
        select(Alert)
        .where(
            Alert.dedup_key == dedup_key,
            Alert.created_at >= cutoff,
            Alert.status == "open",
        )
        .order_by(Alert.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def list_recent(db: Session, limit: int = 20) -> list[Alert]:
    """List recent alerts newest first."""
    return list(
        db.execute(select(Alert).order_by(Alert.created_at.desc()).limit(limit)).scalars().all()
    )


def count_open(db: Session, severity: str | None = None) -> int:
    """Count open alerts, optionally filtered by severity."""
    stmt = select(Alert).where(Alert.status == "open")
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    return len(db.execute(stmt).scalars().all())


def create(db: Session, alert: Alert) -> Alert:
    """Persist a new alert."""
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def update_webhook_status(db: Session, alert: Alert, status: str) -> Alert:
    """Update webhook delivery status."""
    alert.webhook_status = status
    db.commit()
    db.refresh(alert)
    return alert


def get_by_id(db: Session, alert_id: int) -> Alert | None:
    return db.get(Alert, alert_id)


def resolve_alert(
    db: Session,
    alert: Alert,
    resolution: str,
    resolved_by: str | None = None,
) -> Alert:
    alert.resolution = resolution
    alert.resolved_by = resolved_by
    alert.resolved_at = _utc_now()
    alert.status = "resolved"
    db.commit()
    db.refresh(alert)
    return alert


def ack_alert(
    db: Session,
    alert: Alert,
    ack_by: str | None = None,
) -> Alert:
    """Mark an open alert as acknowledged."""
    now = _utc_now()
    alert.status = "ack"
    services = dict(alert.services) if isinstance(alert.services, dict) else {}
    services["ack"] = {"by": ack_by, "at": now.isoformat()}
    alert.services = services
    db.commit()
    db.refresh(alert)
    return alert


def build_quality_report(db: Session, period_days: int = 7) -> dict:
    """Aggregate alert quality metrics for feedback loop."""
    from app.services.analysis_cache import get_guardrail_metrics

    cutoff = _utc_now() - timedelta(days=period_days)
    rows = list(
        db.execute(select(Alert).where(Alert.created_at >= cutoff)).scalars().all()
    )
    total = len(rows)
    resolved = [r for r in rows if r.resolution is not None]
    false_positives = [r for r in resolved if r.resolution == "false_positive"]
    agreed = [r for r in rows if r.agreement is True]

    template_counts: dict[str, int] = {}
    for alert in false_positives:
        templates = []
        if isinstance(alert.services, dict):
            for entry in alert.services.get("top_templates") or alert.services.get("top_messages") or []:
                tid = entry.get("template_id")
                if tid:
                    templates.append(tid)
        for tid in templates:
            template_counts[tid] = template_counts.get(tid, 0) + 1

    top_fp_templates = [
        {"template_id": tid, "count": count}
        for tid, count in sorted(template_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    ]

    guardrails = get_guardrail_metrics()
    return {
        "period_days": period_days,
        "total_alerts": total,
        "resolved_alerts": len(resolved),
        "false_positive_count": len(false_positives),
        "false_positive_rate": round(len(false_positives) / max(len(resolved), 1), 4),
        "agreement_count": len(agreed),
        "agreement_rate": round(len(agreed) / max(total, 1), 4),
        "top_false_positive_templates": top_fp_templates,
        "ai_fallback_count": guardrails["ai_fallback_count"],
        "analysis_cache_hits": guardrails["analysis_cache_hits"],
    }
