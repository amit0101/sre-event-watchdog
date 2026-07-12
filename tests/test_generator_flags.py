"""Generator flags for correlated and latency spikes."""

from generate_logs import generate_logs


def test_correlated_spike_emits_auth_then_payment():
    logs = generate_logs(100, spike=True, correlated_spike=True, start_minutes_ago=5)
    spike_logs = [log for log in logs if log["level"] == "ERROR"]
    services = {log["service"] for log in spike_logs}
    assert "auth-service" in services
    assert "payment-service" in services


def test_latency_spike_high_latency_on_errors():
    logs = generate_logs(100, spike=True, latency_spike=True, start_minutes_ago=5)
    error_latencies = [
        log["latency_ms"]
        for log in logs
        if log["level"] == "ERROR" and log.get("latency_ms")
    ]
    assert error_latencies
    assert max(error_latencies) >= 3000
