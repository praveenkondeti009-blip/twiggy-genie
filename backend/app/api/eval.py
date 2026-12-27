"""Competition evaluation-token endpoint.

``POST /api/eval/token`` mints a fresh, isolated user on every successful call
and returns a bearer token that can be used directly against ``/mcp``. No login
credentials are required: the supplied diet, allergens, city and budget are
stored on the new user's profile and enforced by the same guardrails as any
other account.
"""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.guardrails.allergens import normalize_allergens
from app.models import User

router = APIRouter(prefix="/eval", tags=["eval"])

# Simple in-process sliding-window abuse protection (per client IP).
_rate_lock = threading.Lock()
_rate_buckets: dict[str, list[float]] = {}
_RATE_WINDOW_SECONDS = 60.0


class EvalTokenRequest(BaseModel):
    """The exact competition contract (all fields optional, no extras)."""

    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    allergens: list[str] = Field(default_factory=list)
    city: str | None = Field(default=None, max_length=64)
    budget: int | None = Field(default=None, ge=0)


class EvalTokenResponse(BaseModel):
    token: str


def _check_rate_limit(client_key: str) -> None:
    limit = max(settings.eval_token_rate_limit_per_minute, 1)
    now = time.monotonic()
    with _rate_lock:
        bucket = [t for t in _rate_buckets.get(client_key, []) if now - t < _RATE_WINDOW_SECONDS]
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many evaluation tokens requested; please retry shortly.",
            )
        bucket.append(now)
        _rate_buckets[client_key] = bucket
        # Opportunistic cleanup so the map cannot grow unbounded.
        if len(_rate_buckets) > 10000:
            stale = [
                key
                for key, times in _rate_buckets.items()
                if not any(now - t < _RATE_WINDOW_SECONDS for t in times)
            ]
            for key in stale:
                _rate_buckets.pop(key, None)


@router.post(
    "/token",
    response_model=EvalTokenResponse,
    summary="Create an isolated evaluation user and return a bearer token",
)
def create_eval_token(
    payload: EvalTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    client_key = request.client.host if request.client else "unknown"
    _check_rate_limit(client_key)

    user = User(
        email=f"eval_{uuid.uuid4().hex}@eval.twiggy-genie.local",
        password_hash=hash_password(secrets.token_urlsafe(32)),
        full_name="Evaluation User",
        city=payload.city,
        diet=payload.diet,
        budget=payload.budget,
        allergens=sorted(normalize_allergens(payload.allergens)),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(
        subject=user.id, expires_minutes=settings.eval_token_expire_minutes
    )
    return EvalTokenResponse(token=token)
