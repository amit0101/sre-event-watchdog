"""Alert webhook dispatch with Slack formatting and retry."""

import logging
import time

import httpx

from app.config import Settings, get_settings
from app.models import Alert
from app.schemas import WebhookPayload
from app.services.ensemble import compute_needs_review

logger = logging.getLogger(__name__)

SEVERITY_EMOJI = {"high": ":red_circle:", "medium": ":large_orange_circle:", "low": ":large_green_circle:"}


def build_webhook_payload(alert: Alert) -> WebhookPayload:
    """Build a Slack/Teams-friendly JSON payload."""
    services = alert.services if isinstance(alert.services, dict) else {}
    needs_review = services.get("needs_review")
    if needs_review is None:
        needs_review = compute_needs_review(alert.rule_severity, alert.ai_severity)
    return WebhookPayload(
        alert_id=alert.id,
        severity=alert.severity,
        summary=alert.summary,
        error_count=alert.error_count,
        baseline=alert.baseline,
        window_start=alert.window_start,
        window_end=alert.window_end,
        services=services,
        likely_cause=alert.likely_cause,
        needs_review=needs_review,
        agreement=alert.agreement,
    )


def _is_slack_webhook(url: str) -> bool:
    return "hooks.slack.com" in url or "slack.com/api/" in url


def format_slack_blocks(payload: WebhookPayload) -> dict:
    """Build Slack Block Kit payload for familiar channel formatting."""
    emoji = SEVERITY_EMOJI.get(payload.severity, ":warning:")
    review_line = ""
    if payload.needs_review:
        review_line = "\n:warning: *Needs review* — rule and AI severity disagree."

    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"{emoji} Watchdog Alert #{payload.alert_id}", "emoji": True},
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Severity:*\n`{payload.severity}`"},
                {"type": "mrkdwn", "text": f"*Errors:*\n`{payload.error_count}`"},
                {"type": "mrkdwn", "text": f"*Baseline:*\n`{payload.baseline}/min`"},
                {"type": "mrkdwn", "text": f"*Agreement:*\n`{payload.agreement}`"},
            ],
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Summary*\n{payload.summary}{review_line}",
            },
        },
    ]
    if payload.likely_cause:
        blocks.append(
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Likely cause*\n{payload.likely_cause}"},
            }
        )
    blocks.append(
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": (
                        f"Window: {payload.window_start.isoformat()} → {payload.window_end.isoformat()}"
                    ),
                }
            ],
        }
    )
    return {
        "text": f"Watchdog alert #{payload.alert_id} — {payload.severity}",
        "blocks": blocks,
        "payload": payload.model_dump(mode="json"),
    }


def _post_webhook(url: str, body: dict, timeout: float) -> httpx.Response:
    with httpx.Client(timeout=timeout) as client:
        return client.post(url, json=body, headers={"Content-Type": "application/json"})


def dispatch_webhook(alert: Alert, settings: Settings | None = None) -> str:
    """POST alert payload to configured webhook URL with retry. Returns status string."""
    cfg = settings or get_settings()
    payload = build_webhook_payload(alert)
    payload_dict = payload.model_dump(mode="json")

    if _is_slack_webhook(cfg.webhook_url):
        delivery_body = format_slack_blocks(payload)
    else:
        delivery_body = payload_dict

    if cfg.webhook_url.rstrip("/").endswith("/mock-webhook"):
        from app.api.webhook import record_webhook_payload

        record_webhook_payload(delivery_body if _is_slack_webhook(cfg.webhook_url) else payload_dict)
        return "delivered"

    last_error = ""
    for attempt in range(cfg.webhook_max_retries):
        try:
            response = _post_webhook(cfg.webhook_url, delivery_body, cfg.webhook_timeout_seconds)
            if response.is_success:
                logger.info(
                    "Webhook delivered for alert %s to %s (attempt %s)",
                    alert.id,
                    cfg.webhook_url,
                    attempt + 1,
                )
                return "delivered"
            last_error = f"HTTP {response.status_code}"
            logger.warning(
                "Webhook attempt %s failed for alert %s: %s",
                attempt + 1,
                alert.id,
                last_error,
            )
        except httpx.HTTPError as exc:
            last_error = type(exc).__name__
            logger.warning("Webhook attempt %s error for alert %s: %s", attempt + 1, alert.id, exc)

        if attempt < cfg.webhook_max_retries - 1:
            time.sleep(cfg.webhook_retry_backoff_seconds * (2**attempt))

    logger.error("Webhook failed for alert %s after %s attempts: %s", alert.id, cfg.webhook_max_retries, last_error)
    return f"failed:{last_error}"
