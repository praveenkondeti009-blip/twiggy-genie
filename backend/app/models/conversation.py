"""Conversation, chat-message, pending-order and AI-usage models (Phase 4).

These tables persist the conversational food-ordering session:

* :class:`Conversation` — one chat thread per user.
* :class:`ChatMessage` — the visible transcript (user/assistant/tool rows).
* :class:`ChatPendingOrder` — the human-in-the-loop gate that binds an MCP
  ``confirmation_id`` to an explicit, single-use user approval.
* :class:`AiUsage` — per-call Gemini token/cost accounting.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

# Roles stored in the transcript.
CHAT_ROLES = ("user", "assistant", "system", "tool")

# Lifecycle of a pending human-in-the-loop confirmation.
PENDING_STATUSES = ("pending", "confirmed", "rejected", "expired", "placed")


def _uuid() -> str:
    return str(uuid.uuid4())


class Conversation(Base, TimestampMixin):
    """A single chat thread, scoped to exactly one user."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New conversation")
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Free-form metadata (e.g. remembered preferences snapshot).
    meta: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id",
    )


class ChatMessage(Base):
    """A transcript row. ``role='tool'`` rows power the tool-activity panel."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tool_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Structured payload: tool result summary, order preview, cart snapshot, etc.
    data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class ChatPendingOrder(Base, TimestampMixin):
    """The deterministic human-in-the-loop gate for order placement.

    Order placement is *never* triggered by the model. Instead:

    1. The agent calls ``preview_order`` (read-only) and this row records the
       exact preview plus the MCP ``confirmation_id``.
    2. The conversation pauses (status ``pending``) until the user explicitly
       confirms in the UI or with an unambiguous message.
    3. Only then does the deterministic gate call ``place_order`` (status
       ``placed``) — after re-validating ownership, expiry and cart match.
    """

    __tablename__ = "chat_pending_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confirmation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # The exact preview returned by MCP preview_order (restaurant, lines, totals).
    preview: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    requires_extra_approval: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    extra_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AiUsage(Base):
    """Per-call Gemini token accounting (cost is derived from configurable rates)."""

    __tablename__ = "ai_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
