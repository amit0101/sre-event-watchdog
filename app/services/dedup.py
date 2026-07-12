"""Alert deduplication helpers."""

import hashlib
import json
from datetime import datetime

from app.services.detection import SpikeResult


def _round_window(dt: datetime) -> str:
    return dt.replace(second=0, microsecond=0).isoformat()


def compute_dedup_key(spike: SpikeResult) -> str:
    """
    Build a stable fingerprint for an alert.

    Combines rounded window start, sorted service counts, and top error message
    so repeated analyze calls for the same incident are suppressed.
    """
    services = spike.services.get("service_counts", {})
    top_templates = spike.services.get("top_templates") or spike.services.get("top_messages", [])
    top_template_id = ""
    if top_templates:
        entry = top_templates[0]
        top_template_id = entry.get("template_id") or entry.get("message", "")

    payload = {
        "window": _round_window(spike.window_start),
        "services": {k: services[k] for k in sorted(services)},
        "top_template_id": top_template_id,
        "error_count_bucket": spike.error_count // 5,
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]
