"""Database engine, session factory and connectivity check."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# ``connect_timeout`` keeps the health check fast when PostgreSQL is down.
# ``pool_recycle`` retires connections before a serverless database (e.g. Neon)
# closes them, and ``pool_pre_ping`` guards against any that were dropped while
# idle. Together they avoid handing a dead connection to a request.
engine = create_engine(
    settings.sqlalchemy_database_uri,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    pool_recycle=280,
    future=True,
    connect_args={"connect_timeout": 3},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> tuple[bool, str | None]:
    """Return ``(connected, error_detail)`` for the configured database."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:  # noqa: BLE001 - surface any driver error as text
        return False, f"{type(exc).__name__}: {exc}"
