"""Mock webhook receiver."""

import logging

from fastapi import APIRouter, Request

from app.schemas import WebhookReceiptResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhook"])

_received: list[dict] = []


def record_webhook_payload(payload: dict) -> None:
    """Store a webhook payload in the in-process mock sink."""
    logger.info("Mock webhook received: %s", payload)
    _received.append(payload)


@router.post("/mock-webhook", response_model=WebhookReceiptResponse)
async def mock_webhook(request: Request) -> WebhookReceiptResponse:
    """Local webhook sink that logs and stores received alert payloads."""
    payload = await request.json()
    record_webhook_payload(payload)
    alert_id = payload.get("alert_id")
    return WebhookReceiptResponse(received=True, alert_id=alert_id)


@router.get("/mock-webhook/received")
def mock_webhook_received() -> list[dict]:
    """Debug endpoint: list payloads received by the mock webhook."""
    return _received
