"""Server-sent event contracts for the streaming chat endpoint.

The agent emits exactly these event types. Every payload is JSON and contains
only user-visible data — never hidden reasoning, system prompts, bearer tokens
or provider internals.
"""

from __future__ import annotations

import json
from typing import Any

# Event type names (stable contract shared with the frontend).
MESSAGE_STARTED = "message_started"
TEXT_DELTA = "text_delta"
TOOL_STARTED = "tool_started"
TOOL_COMPLETED = "tool_completed"
CART_UPDATED = "cart_updated"
ORDER_PREVIEW = "order_preview"
CONFIRMATION_REQUIRED = "confirmation_required"
ORDER_PLACED = "order_placed"
ORDER_STATUS = "order_status"
ERROR = "error"
MESSAGE_COMPLETED = "message_completed"

EVENT_TYPES = (
    MESSAGE_STARTED,
    TEXT_DELTA,
    TOOL_STARTED,
    TOOL_COMPLETED,
    CART_UPDATED,
    ORDER_PREVIEW,
    CONFIRMATION_REQUIRED,
    ORDER_PLACED,
    ORDER_STATUS,
    ERROR,
    MESSAGE_COMPLETED,
)


def sse(event: str, data: dict[str, Any]) -> str:
    """Format one Server-Sent Event frame."""
    payload = json.dumps(data, default=str, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"
