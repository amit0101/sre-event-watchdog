"""Background analyze scheduler and baseline refresh."""

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.config import get_settings
from app.db import SessionLocal
from app.services.analysis import run_analysis_pipeline, run_fast_path_pipeline
from app.services.baselines import update_service_baselines

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def _scheduled_analyze() -> None:
    """Run analysis pipeline on scheduler tick."""
    settings = get_settings()
    db = SessionLocal()
    try:
        result = run_analysis_pipeline(
            db,
            window_minutes=settings.detection_window_minutes,
            trigger_source="scheduler",
            settings=settings,
        )
        logger.info(
            "Scheduled analyze: spike=%s created=%s msg=%s",
            result.response.spike_detected,
            result.created,
            result.response.message,
        )
    except Exception:
        logger.exception("Scheduled analyze failed")
    finally:
        db.close()


def _scheduled_baseline_update() -> None:
    """Refresh per-service EWMA baselines."""
    db = SessionLocal()
    try:
        update_service_baselines(db)
        logger.debug("Service baselines updated")
    except Exception:
        logger.exception("Baseline update failed")
    finally:
        db.close()


def _scheduled_fast_path() -> None:
    """Run fast-path detection on a short cadence."""
    settings = get_settings()
    db = SessionLocal()
    try:
        result = run_fast_path_pipeline(db, trigger_source="fast_path", settings=settings)
        if result.created or result.response.spike_detected:
            logger.info(
                "Fast-path analyze: spike=%s created=%s msg=%s",
                result.response.spike_detected,
                result.created,
                result.response.message,
            )
    except Exception:
        logger.exception("Fast-path analyze failed")
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler | None:
    """Start background scheduler if enabled."""
    global _scheduler
    settings = get_settings()
    if not settings.scheduler_enabled:
        logger.info("Scheduler disabled")
        return None
    if _scheduler and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(
        _scheduled_analyze,
        trigger=IntervalTrigger(minutes=settings.analyze_interval_minutes),
        id="analyze_job",
        replace_existing=True,
    )
    _scheduler.add_job(
        _scheduled_baseline_update,
        trigger=IntervalTrigger(seconds=settings.baseline_update_interval_seconds),
        id="baseline_job",
        replace_existing=True,
    )
    _scheduler.add_job(
        _scheduled_fast_path,
        trigger=IntervalTrigger(seconds=settings.fast_path_interval_seconds),
        id="fast_path_job",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "Scheduler started (analyze=%s min, baseline=%s sec, fast_path=%s sec)",
        settings.analyze_interval_minutes,
        settings.baseline_update_interval_seconds,
        settings.fast_path_interval_seconds,
    )
    return _scheduler


def stop_scheduler() -> None:
    """Shutdown background scheduler."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
    _scheduler = None
