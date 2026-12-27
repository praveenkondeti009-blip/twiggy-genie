"""Typed, user-safe error classification for the AI layer.

Errors are mapped to a small, stable set of codes so the API can return a
friendly message and the UI can decide whether to offer a retry — without ever
leaking provider internals, stack traces or credentials to the client.
"""

from __future__ import annotations

# Codes surfaced to clients.
AI_ERROR_CODES = (
    "not_configured",
    "auth",
    "rate_limited",
    "quota",
    "model_unavailable",
    "timeout",
    "safety_blocked",
    "tool_error",
    "unknown",
)


class AIError(Exception):
    """A classified AI failure with a client-safe code and message."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code if code in AI_ERROR_CODES else "unknown"
        self.message = message
        self.retryable = retryable

    def as_dict(self) -> dict[str, str | bool]:
        return {"code": self.code, "message": self.message, "retryable": self.retryable}


def _status_of(exc: Exception) -> int | None:
    for attr in ("status_code", "code", "http_status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    return None


def classify_gemini_error(exc: Exception) -> AIError:
    """Map an arbitrary provider exception to an :class:`AIError`."""
    if isinstance(exc, AIError):
        return exc

    text = f"{type(exc).__name__}: {exc}".lower()
    status = _status_of(exc)

    if status == 429 or "resource_exhausted" in text or "rate limit" in text or "quota" in text:
        # Free-tier quota exhaustion is not helped by an immediate retry.
        code = "quota" if "quota" in text or "resource_exhausted" in text else "rate_limited"
        return AIError(
            code,
            "The assistant is temporarily rate-limited. Please try again shortly.",
            retryable=True,
        )
    if status in (401, 403) or "api key" in text or "permission" in text or "unauthenticated" in text:
        return AIError(
            "auth",
            "The AI service rejected the configured credentials.",
            retryable=False,
        )
    if status == 404 or "not_found" in text or "no longer available" in text:
        return AIError(
            "model_unavailable",
            "The configured AI model is unavailable. Please contact the operator.",
            retryable=False,
        )
    if status == 503 or "unavailable" in text or "overloaded" in text or "high demand" in text:
        return AIError(
            "model_unavailable",
            "The AI model is busy right now. Please try again in a moment.",
            retryable=True,
        )
    if (
        "timeout" in text
        or "timed out" in text
        or "deadline" in text
        or isinstance(exc, TimeoutError)
    ):
        return AIError(
            "timeout",
            "The AI service took too long to respond. Please try again.",
            retryable=True,
        )
    if "safety" in text or "blocked" in text or "prohibited" in text:
        return AIError(
            "safety_blocked",
            "That request could not be processed. Please rephrase it.",
            retryable=False,
        )
    if isinstance(exc, (ConnectionError, OSError)):
        return AIError(
            "timeout",
            "Could not reach the AI service. Please try again.",
            retryable=True,
        )
    return AIError("unknown", "The assistant hit an unexpected error.", retryable=True)
