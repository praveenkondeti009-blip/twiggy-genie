"""Agent runtime: orchestrates one conversational turn end to end.

Responsibilities
----------------
* Persist the user message and rebuild the LLM context (profile + memory).
* Run a **deterministic pre-router** for order confirmation: an unambiguous
  "yes"/"no" referring to a pending preview is handled without the model, so an
  order can never be placed just because the LLM decided to.
* Otherwise run the LangGraph agent against the **real MCP server** using the
  signed-in user's bearer token, streaming events out as they happen.
* Persist the assistant reply, tool activity and any new pending confirmation.
* Expose :func:`confirm_pending` / :func:`reject_pending` for the UI buttons.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage

from app.ai import events as ev
from app.ai.agent import agent_graph
from app.ai.llm import build_chat_model, estimate_cost_usd
from app.ai.mcp_client import MCPToolExecutor, ToolExecutor, mcp_server_url, open_mcp_session
from app.ai.prompts import SYSTEM_PROMPT, preferences_block
from app.ai.tools import AGENT_TOOL_SPECS
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Conversation, User
from app.services import chat as chat_service
from app.services import memory as memory_service

Emitter = Callable[[str, dict[str, Any]], Awaitable[None]]

# --- deterministic confirmation intent -------------------------------------

_AFFIRMATIVE = re.compile(
    r"^(yes|yep|yeah|yup|ok|okay|sure|confirm|confirmed|place it|place the order|"
    r"order it|go ahead|proceed|do it|please do|haan|han|ha|theek hai|thik hai|"
    r"karo|order karo|kar do|confirm karo|sahi hai)\b",
    re.IGNORECASE,
)
_NEGATIVE = re.compile(
    r"^(no|nope|nah|don't|dont|do not|stop|cancel|reject|never mind|nevermind|"
    r"nahi|nahin|mat karo|cancel karo|rehne do)\b",
    re.IGNORECASE,
)
# Any hint of a cart change/disambiguation routes back through the model.
_MODIFIER = re.compile(
    r"\b(add|remove|delete|change|replace|instead|also|but|extra|another|more|less|"
    r"without|make it|plus|minus|update|daal|hata|badal|aur)\b",
    re.IGNORECASE,
)

_CONFIRM_MAX_CHARS = 48


def classify_confirmation(text: str) -> str | None:
    """Return 'affirm' / 'deny' for an unambiguous reply, else ``None``.

    Only short, single-intent messages count; anything mentioning a change is
    sent to the model so the cart can be edited properly.
    """
    cleaned = text.strip()
    if not cleaned or len(cleaned) > _CONFIRM_MAX_CHARS:
        return None
    if _MODIFIER.search(cleaned):
        return None
    if _AFFIRMATIVE.match(cleaned):
        return "affirm"
    if _NEGATIVE.match(cleaned):
        return "deny"
    return None


# --- helpers ---------------------------------------------------------------


def _profile_of(user: User) -> dict[str, Any]:
    return {
        "full_name": user.full_name,
        "city": user.city,
        "diet": user.diet,
        "budget": user.budget,
        "allergens": list(user.allergens or []),
    }


def _build_system_message(user: User, memory: str | None) -> str:
    return f"{SYSTEM_PROMPT}\n{preferences_block(_profile_of(user), memory)}"


async def _publish_preview(
    *, conversation_id: str, user_id: int, preview: dict, emit: Emitter, source: str
) -> None:
    """Persist a pending confirmation for a successful preview and emit it."""
    if not preview.get("can_place") or not preview.get("confirmation_id"):
        await emit(ev.ORDER_PREVIEW, {"preview": preview, "source": source})
        return
    with SessionLocal() as db:
        conversation = db.get(Conversation, conversation_id)
        user = db.get(User, user_id)
        if conversation is None or user is None:
            return
        pending = chat_service.create_pending(db, conversation, user, preview)
        payload = {"preview": preview, "pending_id": pending.id, "source": source}
    await emit(ev.ORDER_PREVIEW, payload)
    await emit(
        ev.CONFIRMATION_REQUIRED,
        {
            "pending_id": pending.id,
            "confirmation_id": pending.confirmation_id,
            "requires_extra_approval": pending.requires_extra_approval,
            "total_amount": preview.get("total_amount"),
            "expires_at": preview.get("expires_at"),
        },
    )


def _content_to_text(content: Any) -> str:
    """Normalise an AIMessage content (str or list of blocks) to plain text."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("text"):
                parts.append(str(block["text"]))
        return " ".join(part for part in parts if part).strip()
    return ""


def _final_text(state: dict[str, Any]) -> str:
    """Return the last non-empty assistant text from the graph state."""
    for message in reversed(state.get("messages") or []):
        if isinstance(message, AIMessage):
            text = _content_to_text(message.content)
            if text:
                return text
    return ""


# --- main entry point ------------------------------------------------------


async def run_turn(
    *,
    user_id: int,
    conversation_id: str,
    token: str,
    user_text: str,
    emit: Emitter,
    llm: BaseChatModel | None = None,
    executor: ToolExecutor | None = None,
) -> dict[str, Any]:
    """Run one turn and stream events. Returns a small summary dict."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        conversation = chat_service.get_conversation(db, user, conversation_id)  # type: ignore[arg-type]
        chat_service.add_message(db, conversation, role="user", content=user_text)
        chat_service.auto_title(conversation, db, user_text)
        history = chat_service.build_llm_history(db, conversation, settings.chat_history_limit)
        memory = memory_service.build_preference_context(db, user)  # type: ignore[arg-type]
        pending = chat_service.active_pending(db, conversation)
        system_message = _build_system_message(user, memory)  # type: ignore[arg-type]

    # --- deterministic confirmation pre-router -----------------------------
    intent = classify_confirmation(user_text) if pending is not None else None
    if pending is not None and intent == "affirm":
        return await confirm_pending(
            user_id=user_id,
            conversation_id=conversation_id,
            pending_id=pending.id,
            token=token,
            emit=emit,
            approve_high_value=pending.requires_extra_approval,
        )
    if pending is not None and intent == "deny":
        return await reject_pending(
            user_id=user_id,
            conversation_id=conversation_id,
            pending_id=pending.id,
            emit=emit,
        )

    # --- LLM + MCP turn ----------------------------------------------------
    owns_session = executor is None
    session_cm = None
    try:
        if executor is None:
            session_cm = open_mcp_session(mcp_server_url(), token)
            session = await session_cm.__aenter__()
            executor = MCPToolExecutor(session)
    except Exception as exc:  # noqa: BLE001 - MCP unreachable
        if session_cm is not None:
            await session_cm.__aexit__(type(exc), exc, None)
        await emit(
            ev.ERROR,
            {
                "code": "tool_error",
                "message": "Could not reach the ordering service. Please try again.",
                "retryable": True,
                "detail": type(exc).__name__,
            },
        )
        await emit(ev.MESSAGE_COMPLETED, {"ok": False})
        return {"ok": False, "error": "mcp_unreachable"}

    try:
        if llm is None:
            llm = build_chat_model(tools=AGENT_TOOL_SPECS, streaming=True)

        from langchain_core.messages import HumanMessage, SystemMessage

        initial_state = {
            "messages": [SystemMessage(content=system_message), *history, HumanMessage(content=user_text)],
            "iterations": 0,
            "tool_events": [],
            "cart": None,
            "preview": None,
            "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        }

        config = {"configurable": {"emit": emit, "llm": llm, "executor": executor}}
        final_state = await agent_graph.ainvoke(initial_state, config=config)

        text = _final_text(final_state)
        if not text:
            text = (
                "I've updated your cart. Tell me when you'd like to see the order "
                "summary, or ask me to change something."
            )
            await emit(ev.TEXT_DELTA, {"delta": text})

        preview = final_state.get("preview")
        cart = final_state.get("cart")
        tool_events = final_state.get("tool_events") or []
        usage = final_state.get("usage") or {}

        # Order tracking events for the UI.
        for event in tool_events:
            if event.get("tool") == "track_order" and event.get("ok"):
                await emit(ev.ORDER_STATUS, {"tracking": (event.get("data") or {})})

        # A cart change after a preview invalidates the pending confirmation.
        if pending is not None and any(
            event.get("tool") in {"add_to_cart", "update_cart_item", "remove_from_cart", "clear_cart"}
            and event.get("ok")
            for event in tool_events
        ):
            with SessionLocal() as db:
                conversation = db.get(Conversation, conversation_id)
                if conversation is not None:
                    row = chat_service.active_pending(db, conversation)
                    if row is not None and row.id == pending.id:
                        chat_service.resolve_pending(db, row, "expired")

        with SessionLocal() as db:
            conversation = chat_service.get_conversation(db, db.get(User, user_id), conversation_id)  # type: ignore[arg-type]
            for event in tool_events:
                chat_service.add_message(
                    db,
                    conversation,
                    role="tool",
                    content=event.get("error_message") or "ok",
                    tool_name=event.get("tool"),
                    data=event,
                    touch=False,
                )
            chat_service.add_message(
                db,
                conversation,
                role="assistant",
                content=text,
                data={"cart": cart, "preview": preview, "usage": usage},
            )
            if usage.get("total_tokens"):
                chat_service.record_usage(
                    db,
                    db.get(User, user_id),  # type: ignore[arg-type]
                    conversation_id=conversation_id,
                    model=settings.gemini_model,
                    input_tokens=int(usage.get("input_tokens", 0)),
                    output_tokens=int(usage.get("output_tokens", 0)),
                    total_tokens=int(usage.get("total_tokens", 0)),
                    cost_usd=estimate_cost_usd(
                        int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
                    ),
                )

        if isinstance(preview, dict):
            await _publish_preview(
                conversation_id=conversation_id,
                user_id=user_id,
                preview=preview,
                emit=emit,
                source="agent",
            )

        await emit(ev.MESSAGE_COMPLETED, {"ok": True})
        return {"ok": True, "text": text, "cart": cart, "preview": preview}
    finally:
        if owns_session and session_cm is not None:
            await session_cm.__aexit__(None, None, None)


# --- deterministic placement gate -----------------------------------------


async def confirm_pending(
    *,
    user_id: int,
    conversation_id: str,
    pending_id: str,
    token: str,
    emit: Emitter,
    approve_high_value: bool = False,
) -> dict[str, Any]:
    """Deterministically validate a pending preview and place the order via MCP."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        conversation = chat_service.get_conversation(db, user, conversation_id)  # type: ignore[arg-type]
        pending = chat_service.get_pending(db, conversation, pending_id)
        status, confirmation_id = pending.status, pending.confirmation_id
        requires_extra = pending.requires_extra_approval
        extra_approved = pending.extra_approved or approve_high_value
        total = pending.preview.get("total_amount")

    if status != "pending":
        await emit(
            ev.ERROR,
            {
                "code": "pending_not_found",
                "message": "That order preview is no longer active. Please preview again.",
                "retryable": False,
            },
        )
        await emit(ev.MESSAGE_COMPLETED, {"ok": False})
        return {"ok": False, "error": "pending_not_active"}

    if requires_extra and not extra_approved:
        # Separate, explicit approval is required above the threshold.
        await emit(
            ev.CONFIRMATION_REQUIRED,
            {
                "pending_id": pending_id,
                "confirmation_id": confirmation_id,
                "requires_extra_approval": True,
                "total_amount": total,
                "message": (
                    "This order is above Rs 2000 and needs a separate confirmation."
                ),
            },
        )
        await emit(ev.MESSAGE_COMPLETED, {"ok": False})
        return {"ok": False, "error": "extra_approval_required"}

    async with open_mcp_session(mcp_server_url(), token) as session:
        executor = MCPToolExecutor(session)
        if requires_extra:
            approval = await executor.call(
                "approve_high_value_order", {"confirmation_id": confirmation_id}
            )
            if not approval.ok:
                await emit(
                    ev.ERROR,
                    {
                        "code": approval.error_code or "tool_error",
                        "message": approval.error_message or "Approval failed.",
                        "retryable": False,
                    },
                )
                with SessionLocal() as db:
                    user = db.get(User, user_id)
                    conversation = chat_service.get_conversation(db, user, conversation_id)  # type: ignore[arg-type]
                    chat_service.resolve_pending(db, chat_service.get_pending(db, conversation, pending_id), "expired")
                await emit(ev.MESSAGE_COMPLETED, {"ok": False})
                return {"ok": False, "error": approval.error_code}
            with SessionLocal() as db:
                user = db.get(User, user_id)
                conversation = chat_service.get_conversation(db, user, conversation_id)  # type: ignore[arg-type]
                row = chat_service.get_pending(db, conversation, pending_id)
                row.extra_approved = True
                db.add(row)
                db.commit()

        result = await executor.call("place_order", {"confirmation_id": confirmation_id})

    if not result.ok:
        await emit(
            ev.ERROR,
            {
                "code": result.error_code or "tool_error",
                "message": result.error_message or "The order could not be placed.",
                "retryable": False,
            },
        )
        with SessionLocal() as db:
            user = db.get(User, user_id)
            conversation = chat_service.get_conversation(db, user, conversation_id)  # type: ignore[arg-type]
            row = chat_service.get_pending(db, conversation, pending_id)
            if row.status == "pending":
                chat_service.resolve_pending(db, row, "expired")
        await emit(ev.MESSAGE_COMPLETED, {"ok": False})
        return {"ok": False, "error": result.error_code}

    order = result.data or {}
    order_id = order.get("order_id")
    with SessionLocal() as db:
        user = db.get(User, user_id)
        conversation = chat_service.get_conversation(db, user, conversation_id)  # type: ignore[arg-type]
        row = chat_service.get_pending(db, conversation, pending_id)
        chat_service.resolve_pending(db, row, "placed", order_id=order_id)
        chat_service.add_message(
            db,
            conversation,
            role="assistant",
            content=f"Order #{order_id} placed. You can track it any time.",
            data={"order": order},
        )
    await emit(ev.ORDER_PLACED, {"order": order, "pending_id": pending_id})
    await emit(ev.MESSAGE_COMPLETED, {"ok": True})
    return {"ok": True, "order": order}


async def reject_pending(
    *, user_id: int, conversation_id: str, pending_id: str, emit: Emitter
) -> dict[str, Any]:
    """Mark a pending preview as rejected (used by the /reject button and 'no')."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        conversation = chat_service.get_conversation(db, user, conversation_id)  # type: ignore[arg-type]
        pending = chat_service.get_pending(db, conversation, pending_id)
        if pending.status == "pending":
            chat_service.resolve_pending(db, pending, "rejected")
            chat_service.add_message(
                db,
                conversation,
                role="assistant",
                content="No problem — I've cancelled that order preview. Your cart is unchanged.",
            )
    await emit(
        ev.MESSAGE_COMPLETED,
        {"ok": True, "rejected": True},
    )
    return {"ok": True, "rejected": True}
