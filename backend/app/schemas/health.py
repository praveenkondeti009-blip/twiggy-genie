"""Health-check response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DatabaseHealth(BaseModel):
    """Database connectivity sub-report."""

    connected: bool = Field(description="Whether the database accepted a query.")
    detail: str | None = Field(default=None, description="Error detail when not connected.")


class HealthResponse(BaseModel):
    """Response body for ``GET /api/health``."""

    status: str = Field(description="Overall service status, e.g. 'ok'.")
    service: str = Field(description="Service name.")
    version: str = Field(description="Service version.")
    environment: str = Field(description="Deployment environment.")
    timestamp: datetime = Field(description="Server time (UTC).")
    database: DatabaseHealth = Field(description="Database connectivity.")
