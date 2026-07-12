"""Optional ingest authentication and payload guards."""

from fastapi import Header, HTTPException

from app.config import get_settings


def verify_ingest_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Require X-API-Key header when INGEST_API_KEY is configured."""
    settings = get_settings()
    if settings.ingest_api_key is None:
        return
    if x_api_key != settings.ingest_api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing ingest API key")


def enforce_size_limit(content: bytes) -> None:
    """Reject payloads exceeding configured ingest size."""
    settings = get_settings()
    if len(content) > settings.ingest_max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Payload exceeds max size of {settings.ingest_max_bytes} bytes",
        )
