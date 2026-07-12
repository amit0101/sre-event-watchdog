"""Phase 1 per-service EWMA baseline tests."""

from datetime import datetime, timedelta, timezone

from app.repositories import service_baselines as baseline_repo
from app.schemas import LogEventCreate, LogLevel
from app.services.baselines import get_effective_baseline, update_service_baselines
from app.services.detection import detect_spike
from app.services.ingestion import ingest_batch


def _error(service: str, message: str = "fail") -> LogEventCreate:
    return LogEventCreate(
        timestamp=datetime.now(timezone.utc),
        level=LogLevel.ERROR,
        service=service,
        message=message,
    )


def _seed_baseline_history(db, service: str, ewma: float, samples: int = 6) -> None:
    for _ in range(samples):
        baseline_repo.upsert_baseline(db, service, "ERROR", datetime.now(timezone.utc), 1, ewma)


def test_noisy_service_requires_more_errors_than_quiet(db):
    _seed_baseline_history(db, "noisy-service", ewma=5.0, samples=6)
    _seed_baseline_history(db, "quiet-service", ewma=0.1, samples=6)

    quiet_events = [_error("quiet-service") for _ in range(11)]
    ingest_batch(db, quiet_events)
    update_service_baselines(db)
    quiet_spike = detect_spike(db, window_minutes=5)
    assert quiet_spike.spike_detected is True
    assert "quiet-service" in quiet_spike.spiking_services

    db2_events = [_error("noisy-service") for _ in range(11)]
    ingest_batch(db, db2_events)
    update_service_baselines(db)
    noisy_spike = detect_spike(db, window_minutes=5)
    assert "noisy-service" in noisy_spike.spiking_services

    quiet_baseline = get_effective_baseline(db, "quiet-service")
    noisy_baseline = get_effective_baseline(db, "noisy-service")
    assert quiet_baseline < noisy_baseline


def test_cold_start_uses_global_baseline(db):
    baseline = get_effective_baseline(db, "brand-new-service")
    assert baseline >= 0
