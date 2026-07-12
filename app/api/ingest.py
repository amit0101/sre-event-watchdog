"""Log ingestion API."""

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import enforce_size_limit, verify_ingest_api_key
from app.config import get_settings
from app.db import get_db
from app.schemas import IngestResponse, LogEventCreate
from app.services.analysis import run_analysis_pipeline
from app.services.ingestion import ingest_batch, ingest_jsonl

router = APIRouter(prefix="/logs", tags=["logs"])


def _maybe_stream_analyze(db: Session, response: IngestResponse, error_count: int) -> IngestResponse:
    """Trigger analyze after ingest when errors were ingested."""
    settings = get_settings()
    if not settings.analyze_on_ingest or error_count <= 0:
        return response
    result = run_analysis_pipeline(
        db,
        window_minutes=settings.detection_window_minutes,
        trigger_source="stream",
        settings=settings,
    )
    response.analyze_triggered = True
    response.analyze_message = result.response.message
    return response


@router.post("/ingest", response_model=IngestResponse)
async def ingest_logs(
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    _: None = Depends(verify_ingest_api_key),
) -> IngestResponse:
    """Ingest logs from a JSONL file upload."""
    if file is None:
        raise HTTPException(status_code=400, detail="JSONL file upload is required")
    raw = await file.read()
    enforce_size_limit(raw)
    response, error_count = ingest_jsonl(db, raw.decode("utf-8"))
    return _maybe_stream_analyze(db, response, error_count)


@router.post("/ingest/raw", response_model=IngestResponse)
async def ingest_logs_raw(
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(verify_ingest_api_key),
) -> IngestResponse:
    """Ingest raw JSONL body (Content-Type: application/x-ndjson or text/plain)."""
    raw = await request.body()
    enforce_size_limit(raw)
    response, error_count = ingest_jsonl(db, raw.decode("utf-8"))
    return _maybe_stream_analyze(db, response, error_count)


@router.post("/ingest/batch", response_model=IngestResponse)
def ingest_logs_batch(
    events: list[LogEventCreate],
    db: Session = Depends(get_db),
    _: None = Depends(verify_ingest_api_key),
) -> IngestResponse:
    """Ingest a JSON array of log events."""
    response, error_count = ingest_batch(db, events)
    return _maybe_stream_analyze(db, response, error_count)
