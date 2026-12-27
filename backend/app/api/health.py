"""Health-check endpoint."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import settings
from app.db.session import check_database_connection
from app.schemas.health import DatabaseHealth, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Service health")
def health() -> HealthResponse:
    """Report service status and database connectivity.

    The endpoint returns HTTP 200 even when the database is unreachable so
    that callers (and the frontend status page) can distinguish a running
    API from a healthy dependency.
    """
    connected, detail = check_database_connection()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(timezone.utc),
        database=DatabaseHealth(connected=connected, detail=detail),
    )
