"""Alerts listing, resolution, and quality reporting API."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Alert
from app.repositories import alerts as alert_repo
from app.schemas import (
    AlertAckRequest,
    AlertQualityReport,
    AlertResolutionRequest,
    AlertResponse,
    AlertsListResponse,
)

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=AlertsListResponse)
def list_alerts(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AlertsListResponse:
    """List recent alerts, newest first."""
    total = db.scalar(select(func.count()).select_from(Alert)) or 0
    rows = alert_repo.list_recent(db, limit=limit)
    return AlertsListResponse(
        alerts=[AlertResponse.model_validate(row) for row in rows],
        total=total,
    )


@router.patch("/{alert_id}/ack", response_model=AlertResponse)
def acknowledge_alert(
    alert_id: int,
    body: AlertAckRequest,
    db: Session = Depends(get_db),
) -> AlertResponse:
    """Acknowledge an open alert (open → ack)."""
    alert = alert_repo.get_by_id(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.status not in {"open", "ack"}:
        raise HTTPException(status_code=409, detail=f"Alert already {alert.status}")
    updated = alert_repo.ack_alert(db, alert, ack_by=body.ack_by)
    return AlertResponse.model_validate(updated)


@router.patch("/{alert_id}/resolution", response_model=AlertResponse)
def resolve_alert(
    alert_id: int,
    body: AlertResolutionRequest,
    db: Session = Depends(get_db),
) -> AlertResponse:
    """Set alert resolution for feedback loop (true/false positive, duplicate, ignored)."""
    alert = alert_repo.get_by_id(db, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    updated = alert_repo.resolve_alert(
        db,
        alert,
        resolution=body.resolution,
        resolved_by=body.resolved_by,
    )
    return AlertResponse.model_validate(updated)


@router.get("/quality-report", response_model=AlertQualityReport)
def alert_quality_report(
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db),
) -> AlertQualityReport:
    """On-demand alert quality report for tuning detection."""
    report = alert_repo.build_quality_report(db, period_days=days)
    return AlertQualityReport.model_validate(report)
