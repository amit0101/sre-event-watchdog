"""Pytest configuration and shared fixtures."""

import os

os.environ.setdefault("OPENAI_API_KEY", "sk-test000000000000000000000000000000000000000000")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("WEBHOOK_URL", "http://testserver/mock-webhook")
os.environ.setdefault("SCHEDULER_ENABLED", "false")
os.environ.setdefault("ANALYZE_ON_INGEST", "true")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, init_test_db
from app.main import create_app


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def db() -> Session:
    init_test_db()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db: Session) -> TestClient:
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def spike_logs_jsonl() -> str:
    """JSONL with concentrated errors in the recent window."""
    from generate_logs import generate_logs

    logs = generate_logs(200, spike=True, spike_ratio=0.9, start_minutes_ago=5)
    import json

    return "\n".join(json.dumps({k: v for k, v in log.items() if v is not None}) for log in logs)
