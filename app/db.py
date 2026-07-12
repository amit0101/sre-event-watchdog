"""Database engine, session factory, and migration helpers."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""


def _build_engine():
    settings = get_settings()
    url = settings.database_url
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        poolclass = StaticPool if url.endswith(":memory:") else None
        return create_engine(url, connect_args=connect_args, poolclass=poolclass)
    return create_engine(url)


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def run_migrations() -> None:
    """Apply Alembic migrations to head."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ALEMBIC_INI))
    command.upgrade(cfg, "head")


def stamp_alembic_head() -> None:
    """Mark current schema as migrated without running scripts."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ALEMBIC_INI))
    command.stamp(cfg, "head")


def _schema_is_current(inspector) -> bool:
    """Return True if schema includes Phase 0 detection enhancement columns/tables."""
    tables = set(inspector.get_table_names())
    required_tables = {
        "log_events",
        "alerts",
        "service_baselines",
        "log_templates",
        "window_history",
    }
    if not required_tables.issubset(tables):
        return False
    log_cols = {col["name"] for col in inspector.get_columns("log_events")}
    alert_cols = {col["name"] for col in inspector.get_columns("alerts")}
    return (
        {"host", "pod", "region", "http_status", "latency_ms", "template_id"}.issubset(log_cols)
        and {"dedup_key", "status", "trigger_source", "rule_severity", "agreement", "resolution"}.issubset(
            alert_cols
        )
    )


def init_db() -> None:
    """Ensure schema exists and apply pending Alembic migrations."""
    from sqlalchemy import inspect

    import app.models  # noqa: F401

    inspector = inspect(engine)
    tables = inspector.get_table_names()
    if not tables:
        Base.metadata.create_all(bind=engine)
        stamp_alembic_head()
        return
    if _schema_is_current(inspector):
        stamp_alembic_head()
        return
    run_migrations()


def init_test_db() -> None:
    """Initialize an isolated schema for tests (no migration side effects)."""
    import app.models  # noqa: F401

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    stamp_alembic_head()


def get_db() -> Generator[Session, None, None]:
    """Yield a database session for request-scoped dependency injection."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> bool:
    """Return True if the database is reachable."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
