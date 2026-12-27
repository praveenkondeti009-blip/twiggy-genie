"""Shared guardrail error type.

A :class:`GuardrailViolation` is raised by the deterministic guardrail services
whenever a request breaks a safety or business rule. The API layer maps it onto
a consistent HTTP error, and the MCP/agent layer (Phase 3) will surface the same
``code``/``message`` pair to the LLM. This keeps a single source of truth for
every rule so the agent can never bypass it.
"""

from __future__ import annotations


class GuardrailViolation(Exception):
    """Raised when a dish/cart/order request violates a guardrail rule."""

    def __init__(self, code: str, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

    def as_detail(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}
