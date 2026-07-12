"""Detection and analysis API."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import AnalyzeRequest, AnalyzeResponse
from app.services.analysis import run_analysis_pipeline

router = APIRouter(tags=["analyze"])


@router.post("/analyze", response_model=AnalyzeResponse)
def run_analyze(
    body: AnalyzeRequest | None = None,
    db: Session = Depends(get_db),
) -> AnalyzeResponse:
    """Run spike detection; enrich with AI and persist alert on breach."""
    req = body or AnalyzeRequest()
    result = run_analysis_pipeline(
        db,
        window_minutes=req.window_minutes,
        trigger_source="manual",
    )
    return result.response
