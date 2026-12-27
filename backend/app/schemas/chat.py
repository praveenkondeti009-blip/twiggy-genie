"""Chat API schemas (conversations, messages, pending confirmations, memory)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    last_message_at: datetime
    created_at: datetime


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    tool_name: str | None = None
    data: dict[str, Any] | None = None
    created_at: datetime


class PendingOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    confirmation_id: str
    preview: dict[str, Any]
    status: str
    requires_extra_approval: bool
    extra_approved: bool
    order_id: int | None = None
    expires_at: datetime | None = None


class ConversationDetailOut(BaseModel):
    conversation: ConversationOut
    messages: list[ChatMessageOut]
    pending: PendingOrderOut | None = None


class SendMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ConfirmRequest(BaseModel):
    pending_id: str = Field(min_length=1, max_length=64)
    # Second, explicit approval for orders above the high-value threshold.
    approve_high_value: bool = False


class RejectRequest(BaseModel):
    pending_id: str = Field(min_length=1, max_length=64)


class MemoryOut(BaseModel):
    orders_considered: int
    top_cuisines: list[str]
    top_restaurants: list[str]
    average_spend: int | None = None
    memory_reset_at: datetime | None = None
    note: str = (
        "Remembered preferences are suggestions only and never override your current "
        "request, diet, allergens or budget."
    )
