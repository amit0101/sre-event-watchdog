#!/usr/bin/env python3
"""Synthetic JSONL log generator with optional error-spike injection."""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timedelta, timezone

SERVICES = ["api-gateway", "auth-service", "payment-service", "inventory-service", "notification-service"]
HOSTS = ["host-a", "host-b", "host-c"]
PODS = ["pod-1", "pod-2", "pod-3", "pod-4"]
REGIONS = ["us-east-1", "us-west-2", "eu-west-1"]
INFO_MESSAGES = [
    "Request processed successfully",
    "Health check passed",
    "Cache hit for user session",
    "Background job completed",
    "Connected to upstream database",
]
WARN_MESSAGES = [
    "Retry attempt 2/3 for downstream call",
    "Response latency above p95 threshold",
    "Deprecated API endpoint used",
    "Circuit breaker half-open",
]
ERROR_MESSAGES = [
    "Connection timeout to payment-service",
    "Database query failed: connection reset",
    "Unhandled exception in request handler",
    "Failed to authenticate JWT token",
    "Out of memory in worker process",
    "Dependency unavailable: inventory-service",
]


def _http_status_for_level(level: str) -> int:
    if level == "ERROR":
        return random.choice([500, 502, 503, 504])
    if level == "WARN":
        return random.choice([429, 499, 200])
    return random.choice([200, 201, 204])


def _latency_for_level(level: str) -> int:
    if level == "ERROR":
        return random.randint(800, 5000)
    if level == "WARN":
        return random.randint(300, 1200)
    return random.randint(20, 180)


def generate_logs(
    count: int,
    spike: bool = False,
    spike_ratio: float = 0.6,
    start_minutes_ago: int = 60,
    enriched: bool = True,
    correlated_spike: bool = False,
    latency_spike: bool = False,
) -> list[dict]:
    """Generate synthetic log events spread over a time window."""
    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=start_minutes_ago)
    logs: list[dict] = []

    for i in range(count):
        progress = i / max(count - 1, 1)
        ts = start + timedelta(seconds=progress * start_minutes_ago * 60)

        in_spike_window = spike and progress >= 0.9
        spike_service = SERVICES[2] if spike else None

        if correlated_spike and in_spike_window:
            # auth-service fails first, payment-service follows ~30s later
            if progress < 0.95:
                level = "ERROR"
                message = "Failed to authenticate JWT token"
                service = "auth-service"
            else:
                level = "ERROR"
                message = "Connection timeout to payment-service"
                service = "payment-service"
        elif in_spike_window and random.random() < spike_ratio:
            level = "ERROR"
            message = random.choice(ERROR_MESSAGES)
            service = spike_service or random.choice(SERVICES)
        elif random.random() < 0.08:
            level = "ERROR"
            message = random.choice(ERROR_MESSAGES)
            service = random.choice(SERVICES)
        elif random.random() < 0.15:
            level = "WARN"
            message = random.choice(WARN_MESSAGES)
            service = random.choice(SERVICES)
        else:
            level = "INFO"
            message = random.choice(INFO_MESSAGES)
            service = random.choice(SERVICES)

        entry: dict = {
            "timestamp": ts.isoformat(),
            "level": level,
            "service": service,
            "message": message,
        }
        if level == "ERROR":
            entry["trace_id"] = f"trace-{random.randint(100000, 999999)}"
        if enriched:
            latency = _latency_for_level(level)
            if latency_spike and level == "ERROR" and in_spike_window:
                latency = random.randint(3000, 8000)
            entry.update(
                {
                    "host": random.choice(HOSTS),
                    "pod": random.choice(PODS),
                    "region": random.choice(REGIONS),
                    "http_status": _http_status_for_level(level),
                    "latency_ms": latency,
                }
            )
        logs.append(entry)

    return logs


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic JSONL application logs")
    parser.add_argument("-n", "--count", type=int, default=120, help="Number of log lines")
    parser.add_argument("-o", "--output", type=str, default="-", help="Output file (- for stdout)")
    parser.add_argument("--spike", action="store_true", help="Inject error spike in final window")
    parser.add_argument(
        "--correlated-spike",
        action="store_true",
        help="Inject auth-service then payment-service correlated spike",
    )
    parser.add_argument(
        "--latency-spike",
        action="store_true",
        help="Bias spike-window ERROR logs to very high latency",
    )
    parser.add_argument("--spike-ratio", type=float, default=0.7, help="Error ratio during spike window")
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Omit enriched fields (host, pod, region, http_status, latency_ms)",
    )
    args = parser.parse_args()

    logs = generate_logs(
        args.count,
        spike=args.spike or args.correlated_spike,
        spike_ratio=args.spike_ratio,
        enriched=not args.plain,
        correlated_spike=args.correlated_spike,
        latency_spike=args.latency_spike,
    )
    lines = [json.dumps(entry) for entry in logs]

    if args.output == "-":
        sys.stdout.write("\n".join(lines) + "\n")
    else:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"Wrote {len(lines)} lines to {args.output}")


if __name__ == "__main__":
    main()
