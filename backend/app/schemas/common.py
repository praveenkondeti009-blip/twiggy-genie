"""Shared API schemas (pagination, errors)."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """A paginated list response."""

    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class ErrorBody(BaseModel):
    """Consistent error envelope for guardrail and business-rule failures."""

    code: str
    message: str
