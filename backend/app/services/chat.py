"""Conversation persistence: threads, transcript and the pending-order gate."""

from __future__ import annotations

from datetime import datetime, timezone

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.guardrails import GuardrailViolation
from app.models import AiUsage, ChatMessage, ChatPendingOrder, Conversation, User


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_conversation(db: Session, user: User, title: str | None = None) -> Conversation:
    conversation = Conversation(user_id=user.id, title=title or "New conversation")
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def list_conversations(db: Session, user: User) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
    )
    return list(db.scalars(stmt))


def get_conversation(db: Session, user: User, conversation_id: str) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        # Same error whether it is missing or another user's: no enumeration leak.
        raise GuardrailViolation(
            "conversation_not_found", "Conversation not found.", status_code=404
        )
    return conversation


def delete_conversation(db: Session, user: User, conversation_id: str) -> None:
    conversation = get_conversation(db, user, conversation_id)
    db.delete(conversation)
    db.commit()


def clear_conversation(db: Session, user: User, conversation_id: str) -> None:
    """Delete every message in a conversation but keep the thread itself."""
    conversation = get_conversation(db, user, conversation_id)
    for message in list(conversation.messages):
        db.delete(message)
    db.commit()


def add_message(
    db: Session,
    conversation: Conversation,
    *,
    role: str,
    content: str,
    tool_name: str | None = None,
    data: dict | None = None,
    touch: bool = True,
) -> ChatMessage:
    message = ChatMessage(
        conversation_id=conversation.id,
        role=role,
        content=content or "",
        tool_name=tool_name,
        data=data,
    )
    db.add(message)
    if touch:
        conversation.last_message_at = _now()
        db.add(conversation)
    db.commit()
    db.refresh(message)
    return message


def transcript(db: Session, conversation: Conversation, limit: int | None = None) -> list[ChatMessage]:
    messages = list(conversation.messages)
    if limit is not None and limit > 0:
        return messages[-limit:]
    return messages


def build_llm_history(
    db: Session, conversation: Conversation, limit: int
) -> list[BaseMessage]:
    """Replay the visible conversation as LLM messages (text turns only)."""
    history: list[BaseMessage] = []
    for message in transcript(db, conversation, limit=limit):
        if message.role == "user":
            history.append(HumanMessage(content=message.content))
        elif message.role == "assistant" and message.content.strip():
            history.append(AIMessage(content=message.content))
    return history


def auto_title(conversation: Conversation, db: Session, first_text: str) -> None:
    """Set a short human title from the first user message."""
    if conversation.title and conversation.title != "New conversation":
        return
    title = " ".join(first_text.strip().split())
    conversation.title = (title[:60] + "...") if len(title) > 60 else (title or "New conversation")
    db.add(conversation)
    db.commit()


# --- pending-order gate ----------------------------------------------------


def active_pending(db: Session, conversation: Conversation) -> ChatPendingOrder | None:
    """Return the newest still-pending confirmation for this conversation."""
    stmt = (
        select(ChatPendingOrder)
        .where(
            ChatPendingOrder.conversation_id == conversation.id,
            ChatPendingOrder.status == "pending",
        )
        .order_by(ChatPendingOrder.id.desc())
    )
    return db.scalars(stmt).first()


def get_pending(db: Session, conversation: Conversation, pending_id: str) -> ChatPendingOrder:
    pending = db.get(ChatPendingOrder, pending_id)
    if pending is None or pending.conversation_id != conversation.id:
        raise GuardrailViolation(
            "pending_not_found", "No matching pending order preview.", status_code=404
        )
    return pending


def create_pending(
    db: Session, conversation: Conversation, user: User, preview: dict
) -> ChatPendingOrder:
    """Supersede any older pending preview and record this one."""
    for previous in db.scalars(
        select(ChatPendingOrder).where(
            ChatPendingOrder.conversation_id == conversation.id,
            ChatPendingOrder.status == "pending",
        )
    ):
        previous.status = "expired"
        previous.resolved_at = _now()
        db.add(previous)

    pending = ChatPendingOrder(
        conversation_id=conversation.id,
        user_id=user.id,
        confirmation_id=str(preview.get("confirmation_id") or ""),
        preview=preview,
        status="pending",
        requires_extra_approval=bool(preview.get("requires_extra_approval")),
        expires_at=preview.get("expires_at"),
    )
    db.add(pending)
    db.commit()
    db.refresh(pending)
    return pending


def resolve_pending(
    db: Session, pending: ChatPendingOrder, status: str, order_id: int | None = None
) -> ChatPendingOrder:
    pending.status = status
    pending.resolved_at = _now()
    if order_id is not None:
        pending.order_id = order_id
    db.add(pending)
    db.commit()
    db.refresh(pending)
    return pending


# --- usage accounting ------------------------------------------------------


def record_usage(
    db: Session,
    user: User,
    *,
    conversation_id: str | None,
    model: str,
    input_tokens: int,
    output_tokens: int,
    total_tokens: int,
    cost_usd: float,
) -> None:
    db.add(
        AiUsage(
            user_id=user.id,
            conversation_id=conversation_id,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
        )
    )
    db.commit()
