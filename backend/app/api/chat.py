"""Conversational ordering API.

All endpoints require a bearer token and are strictly isolated per user.

Streaming endpoints (``/messages``, ``/confirm``, ``/reject``) return
``text/event-stream``. They emit only the stable, user-visible event set defined
in :mod:`app.ai.events` — never hidden reasoning, system prompts or credentials.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.ai import events as ev
from app.api.deps import get_bearer_token, get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.chat import (
    ChatMessageOut,
    ConfirmRequest,
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    MemoryOut,
    PendingOrderOut,
    RejectRequest,
    SendMessageRequest,
)
from app.services import agent_runtime, chat as chat_service, memory as memory_service

router = APIRouter(prefix="/chat", tags=["chat"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _stream(runner) -> StreamingResponse:
    """Wrap an async runner that pushes ``(event, data)`` onto a queue."""

    async def generator() -> AsyncIterator[str]:
        queue: asyncio.Queue = asyncio.Queue()

        async def emit(event: str, data: dict) -> None:
            await queue.put((event, data))

        async def run() -> None:
            try:
                await runner(emit)
            except Exception as exc:  # noqa: BLE001 - never leak internals
                with contextlib.suppress(Exception):
                    await emit(
                        ev.ERROR,
                        {
                            "code": "unknown",
                            "message": "The assistant hit an unexpected error.",
                            "detail": type(exc).__name__,
                        },
                    )
            finally:
                await queue.put(None)

        task = asyncio.create_task(run())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield ev.sse(item[0], item[1])
        finally:
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    return StreamingResponse(generator(), media_type="text/event-stream", headers=_SSE_HEADERS)


# --- conversations ---------------------------------------------------------


@router.post(
    "/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new conversation",
)
def create_conversation(
    payload: ConversationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    conversation = chat_service.create_conversation(db, user, payload.title)
    return ConversationOut.model_validate(conversation)


@router.get("/conversations", response_model=list[ConversationOut], summary="List conversations")
def list_conversations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ConversationOut]:
    return [ConversationOut.model_validate(c) for c in chat_service.list_conversations(db, user)]


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailOut,
    summary="Get a conversation with its transcript and pending order",
)
def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    conversation = chat_service.get_conversation(db, user, conversation_id)
    pending = chat_service.active_pending(db, conversation)
    return ConversationDetailOut(
        conversation=ConversationOut.model_validate(conversation),
        messages=[ChatMessageOut.model_validate(m) for m in conversation.messages],
        pending=PendingOrderOut.model_validate(pending) if pending else None,
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation",
)
def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    chat_service.delete_conversation(db, user, conversation_id)


@router.post(
    "/conversations/{conversation_id}/clear",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear a conversation's messages",
)
def clear_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    chat_service.clear_conversation(db, user, conversation_id)


# --- streaming turns -------------------------------------------------------


@router.post(
    "/conversations/{conversation_id}/messages",
    summary="Send a message and stream the assistant's reply (SSE)",
)
def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    user: User = Depends(get_current_user),
    token: str = Depends(get_bearer_token),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    # Validate ownership eagerly so a bad id fails before the stream opens.
    chat_service.get_conversation(db, user, conversation_id)

    return _stream(
        lambda emit: agent_runtime.run_turn(
            user_id=user.id,
            conversation_id=conversation_id,
            token=token,
            user_text=payload.message,
            emit=emit,
        )
    )


@router.post(
    "/conversations/{conversation_id}/confirm",
    summary="Confirm the pending order preview (SSE)",
)
def confirm_order(
    conversation_id: str,
    payload: ConfirmRequest,
    user: User = Depends(get_current_user),
    token: str = Depends(get_bearer_token),
) -> StreamingResponse:
    return _stream(
        lambda emit: agent_runtime.confirm_pending(
            user_id=user.id,
            conversation_id=conversation_id,
            pending_id=payload.pending_id,
            token=token,
            emit=emit,
            approve_high_value=payload.approve_high_value,
        )
    )


@router.post(
    "/conversations/{conversation_id}/reject",
    summary="Reject the pending order preview (SSE)",
)
def reject_order(
    conversation_id: str,
    payload: RejectRequest,
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    return _stream(
        lambda emit: agent_runtime.reject_pending(
            user_id=user.id,
            conversation_id=conversation_id,
            pending_id=payload.pending_id,
            emit=emit,
        )
    )


# --- preference memory -----------------------------------------------------


@router.get("/memory", response_model=MemoryOut, summary="Get remembered preferences")
def get_memory(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> MemoryOut:
    summary = memory_service.derive_preferences(db, user)
    return MemoryOut(
        orders_considered=summary["orders_considered"],
        top_cuisines=summary["top_cuisines"],
        top_restaurants=summary["top_restaurants"],
        average_spend=summary["average_spend"],
        memory_reset_at=user.memory_reset_at,
    )


@router.delete("/memory", response_model=MemoryOut, summary="Clear remembered preferences")
def clear_memory(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> MemoryOut:
    memory_service.reset_memory(user, datetime.now(timezone.utc))
    db.add(user)
    db.commit()
    db.refresh(user)
    summary = memory_service.derive_preferences(db, user)
    return MemoryOut(
        orders_considered=summary["orders_considered"],
        top_cuisines=summary["top_cuisines"],
        top_restaurants=summary["top_restaurants"],
        average_spend=summary["average_spend"],
        memory_reset_at=user.memory_reset_at,
    )
