"""Phase 4 end-to-end conversational scenarios (deterministic).

Each scenario replays a realistic natural-language request through the LangGraph
agent exactly as the chat endpoint does (``agent_runtime.run_turn``) with:

* a **scripted chat model** (deterministic stand-in for Gemini), and
* a **recording MCP executor** (deterministic stand-in for the live MCP client).

Assertions prove that the agent selected the correct MCP tools, emitted the
expected streaming events and produced a final reply. Dataset values (dish ids,
cities) come from the real seeded catalog where relevant, so the scenarios are
grounded in the competition dataset while remaining fully reproducible.

Live behaviour against the real Gemini + MCP stack is covered separately by
``test_phase4_live.py`` and ``scripts/e2e_debug.py``.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from langchain_core.messages import AIMessageChunk

from app.ai import events as ev
from app.ai.mcp_client import RecordingExecutor, ToolResult
from app.db.session import SessionLocal
from app.models import User
from app.services import agent_runtime
from app.services import chat as chat_service

MUTATING_CART_TOOLS = {"add_to_cart", "update_cart_item", "remove_from_cart", "clear_cart"}


# --- deterministic doubles -------------------------------------------------


class ScriptedChatModel:
    """Replays a scripted list of ``{"text", "tool_calls"}`` steps."""

    def __init__(self, steps: list[dict]) -> None:
        self._steps = list(steps)
        self._index = 0

    def bind_tools(self, tools):  # noqa: ANN001 - duck-typed
        return self

    async def astream(self, messages):  # noqa: ANN001 - duck-typed
        step = self._steps[min(self._index, len(self._steps) - 1)]
        self._index += 1
        text = step.get("text") or ""
        if text:
            midpoint = max(len(text) // 2, 1)
            for piece in (text[:midpoint], text[midpoint:]):
                if piece:
                    yield AIMessageChunk(content=piece)
        calls = step.get("tool_calls") or []
        yield AIMessageChunk(
            content="",
            tool_call_chunks=[
                {
                    "name": call["name"],
                    "args": json.dumps(call.get("args") or {}),
                    "id": call.get("id") or f"call_{i}",
                    "index": i,
                }
                for i, call in enumerate(calls)
            ],
            usage_metadata={"input_tokens": 11, "output_tokens": 5, "total_tokens": 16},
        )


class _FakeSession:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *exc):  # noqa: ANN002
        return False


def _collector() -> tuple[list, object]:
    events: list[tuple[str, dict]] = []

    async def emit(event: str, data: dict) -> None:
        events.append((event, data))

    return events, emit


def _names(events: list[tuple[str, dict]]) -> list[str]:
    return [name for name, _ in events]


def preview_payload(**overrides) -> dict:
    payload = {
        "can_place": True,
        "confirmation_id": str(uuid.uuid4()),
        "restaurant_id": "R001",
        "restaurant_name": "Test Kitchen",
        "items": [{"dish_id": "D1", "name": "Paneer Tikka", "quantity": 1, "line_total": 100}],
        "subtotal": 100,
        "delivery_fee": 30,
        "platform_fee": 10,
        "tax_amount": 5,
        "total_amount": 145,
        "eta_minutes": 30,
        "requires_extra_approval": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=3)).isoformat(),
        "validations": [],
    }
    payload.update(overrides)
    return payload


def _new_user(db_available: bool, make_user, **kw) -> int:
    return make_user(**kw)["user"]["id"]


def _conversation_for(user_id: int) -> str:
    with SessionLocal() as db:
        user = db.get(User, user_id)
        return chat_service.create_conversation(db, user, None).id


def _run_turn(user_id: int, conversation_id: str, text: str, steps: list[dict], executor):
    events, emit = _collector()

    async def go():
        return await agent_runtime.run_turn(
            user_id=user_id,
            conversation_id=conversation_id,
            token="test-token",
            user_text=text,
            emit=emit,
            llm=ScriptedChatModel(steps),
            executor=executor,
        )

    return asyncio.run(go()), events


def _assert_ok(result: dict, events: list) -> None:
    assert result["ok"] is True
    assert ev.MESSAGE_STARTED in _names(events)
    assert ev.TEXT_DELTA in _names(events)
    assert ev.MESSAGE_COMPLETED in _names(events)


# --- scenarios 1-5: discovery ----------------------------------------------


def test_scenario_vegetarian_under_budget(db_available: bool, make_user) -> None:
    """'Find vegetarian food under ₹300.'"""
    user_id = _new_user(db_available, make_user, diet="veg", city="Mumbai")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "search_restaurants": ToolResult(
                ok=True, tool="search_restaurants", data={"items": [{"id": "R001"}]}
            )
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Find vegetarian food under ₹300",
        [
            {"tool_calls": [{"name": "search_restaurants", "args": {"city": "Mumbai", "diet": "veg", "max_price": 300}}]},
            {"text": "Here are vegetarian dishes under ₹300."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("search_restaurants", {"city": "Mumbai", "diet": "veg", "max_price": 300}) in executor.calls
    assert ev.TOOL_STARTED in _names(events) and ev.TOOL_COMPLETED in _names(events)


def test_scenario_biryani_near_me(db_available: bool, make_user) -> None:
    """'Find biryani near me.'"""
    user_id = _new_user(db_available, make_user, city="Delhi")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "search_restaurants": ToolResult(
                ok=True, tool="search_restaurants", data={"items": [{"id": "R010"}]}
            )
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Find biryani near me",
        [
            {"tool_calls": [{"name": "search_restaurants", "args": {"city": "Delhi", "query": "biryani"}}]},
            {"text": "Here are biryani places near you in Delhi."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert executor.calls == [("search_restaurants", {"city": "Delhi", "query": "biryani"})]


def test_scenario_delivery_within_30_minutes(db_available: bool, make_user) -> None:
    """'Show restaurants delivering within 30 minutes.'"""
    user_id = _new_user(db_available, make_user, city="Bengaluru")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "search_restaurants": ToolResult(ok=True, tool="search_restaurants", data={"items": []})
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Show restaurants delivering within 30 minutes",
        [
            {"tool_calls": [{"name": "search_restaurants", "args": {"city": "Bengaluru", "max_eta_minutes": 30}}]},
            {"text": "These restaurants deliver within 30 minutes."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("search_restaurants", {"city": "Bengaluru", "max_eta_minutes": 30}) in executor.calls


def test_scenario_jain_under_500(db_available: bool, make_user) -> None:
    """'Find Jain food under ₹500.'"""
    user_id = _new_user(db_available, make_user, diet="jain", city="Pune")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "search_restaurants": ToolResult(ok=True, tool="search_restaurants", data={"items": []})
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Find Jain food under ₹500",
        [
            {"tool_calls": [{"name": "search_restaurants", "args": {"city": "Pune", "jain": True, "max_price": 500}}]},
            {"text": "Here are Jain-friendly options under ₹500."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("search_restaurants", {"city": "Pune", "jain": True, "max_price": 500}) in executor.calls


def test_scenario_peanut_allergy_suggestion(db_available: bool, make_user) -> None:
    """'I am allergic to peanuts. Suggest something safe.'"""
    user_id = _new_user(db_available, make_user, allergens=["peanuts"], city="Chennai")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "search_restaurants": ToolResult(ok=True, tool="search_restaurants", data={"items": []})
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "I am allergic to peanuts. Suggest something safe.",
        [
            {"tool_calls": [{"name": "search_restaurants", "args": {"city": "Chennai", "exclude_allergens": ["peanuts"]}}]},
            {"text": "I've excluded peanuts — these options should be safe for you."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("search_restaurants", {"city": "Chennai", "exclude_allergens": ["peanuts"]}) in executor.calls


# --- scenarios 6-9: cart editing -------------------------------------------


def test_scenario_add_two_paneer_biryani(db_available: bool, make_user, pick_dish) -> None:
    """'Add two paneer biryanis.'"""
    dish = pick_dish(veg_type="veg")
    user_id = _new_user(db_available, make_user, city="Mumbai")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "add_to_cart": ToolResult(
                ok=True, tool="add_to_cart", data={"cart": {"cart_id": 1, "items": [{"dish_id": dish.id, "quantity": 2}]}}
            )
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Add two paneer biryanis",
        [
            {"tool_calls": [{"name": "add_to_cart", "args": {"dish_id": dish.id, "quantity": 2}}]},
            {"text": "Added two to your cart."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("add_to_cart", {"dish_id": dish.id, "quantity": 2}) in executor.calls
    assert ev.CART_UPDATED in _names(events)


def test_scenario_remove_one_biryani(db_available: bool, make_user, pick_dish) -> None:
    """'Remove one biryani.'"""
    dish = pick_dish(veg_type="veg")
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "update_cart_item": ToolResult(
                ok=True, tool="update_cart_item", data={"cart": {"cart_id": 1, "items": []}}
            )
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Remove one biryani",
        [
            {"tool_calls": [{"name": "update_cart_item", "args": {"dish_id": dish.id, "quantity": 1}}]},
            {"text": "Updated your cart — one remains."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert executor.calls[0][0] == "update_cart_item"
    assert ev.CART_UPDATED in _names(events)


def test_scenario_make_it_less_spicy(db_available: bool, make_user, pick_dish) -> None:
    """'Make it less spicy.'"""
    dish = pick_dish(veg_type="veg")
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "update_cart_item": ToolResult(
                ok=True, tool="update_cart_item", data={"cart": {"cart_id": 1, "items": []}}
            )
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Make it less spicy",
        [
            {"tool_calls": [{"name": "update_cart_item", "args": {"dish_id": dish.id, "spice_level": "mild"}}]},
            {"text": "Done — I've set it to mild."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("update_cart_item", {"dish_id": dish.id, "spice_level": "mild"}) in executor.calls


def test_scenario_replace_with_cheaper(db_available: bool, make_user, pick_dish) -> None:
    """'Replace the current dish with something cheaper.'"""
    expensive = pick_dish(veg_type="veg", order_by_price_desc=True)
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "remove_from_cart": ToolResult(ok=True, tool="remove_from_cart", data={"cart": {"cart_id": 1, "items": []}}),
            "add_to_cart": ToolResult(ok=True, tool="add_to_cart", data={"cart": {"cart_id": 1, "items": []}}),
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Replace the current dish with something cheaper",
        [
            {"tool_calls": [{"name": "remove_from_cart", "args": {"dish_id": expensive.id}}]},
            {"tool_calls": [{"name": "add_to_cart", "args": {"dish_id": "cheaper_dish", "quantity": 1}}]},
            {"text": "I've swapped it for a cheaper option."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert [n for n, _ in executor.calls] == ["remove_from_cart", "add_to_cart"]
    assert _names(events).count(ev.CART_UPDATED) == 2


# --- scenarios 10-11: cart read / multi-turn context -----------------------


def test_scenario_what_is_my_total(db_available: bool, make_user) -> None:
    """'What is my total?' — a read must never mutate the cart."""
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "view_cart": ToolResult(
                ok=True,
                tool="view_cart",
                data={"cart_id": 1, "items": [], "subtotal": 200, "total_amount": 245},
            )
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "What is my total?",
        [
            {"tool_calls": [{"name": "view_cart", "args": {}}]},
            {"text": "Your cart total is ₹245."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("view_cart", {}) in executor.calls
    assert not (MUTATING_CART_TOOLS & {n for n, _ in executor.calls})
    assert ev.CART_UPDATED in _names(events)


def test_scenario_multi_turn_cart_context(db_available: bool, make_user, pick_dish) -> None:
    """Multi-turn: add in turn 1, then 'what is my total' in turn 2."""
    dish = pick_dish(veg_type="veg")
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "add_to_cart": ToolResult(ok=True, tool="add_to_cart", data={"cart": {"cart_id": 1, "items": [{"dish_id": dish.id, "quantity": 1}]}}),
            "view_cart": ToolResult(ok=True, tool="view_cart", data={"cart_id": 1, "items": [{"dish_id": dish.id, "quantity": 1}], "total_amount": 145}),
        }
    )
    result1, _ = _run_turn(
        user_id, conv, "Add one dish",
        [{"tool_calls": [{"name": "add_to_cart", "args": {"dish_id": dish.id, "quantity": 1}}]}, {"text": "Added."}],
        executor,
    )
    result2, events2 = _run_turn(
        user_id, conv, "What is my total now?",
        [{"tool_calls": [{"name": "view_cart", "args": {}}]}, {"text": "Your total is ₹145."}],
        executor,
    )
    assert result1["ok"] is True and result2["ok"] is True
    assert [n for n, _ in executor.calls] == ["add_to_cart", "view_cart"]
    # History persisted across turns in the same conversation.
    with SessionLocal() as db:
        user = db.get(User, user_id)
        history = chat_service.build_llm_history(db, chat_service.get_conversation(db, user, conv), 20)
    assert len(history) >= 4  # user, assistant, user, assistant


# --- scenarios 12-13: tracking & cancellation ------------------------------


def test_scenario_where_is_my_order(db_available: bool, make_user) -> None:
    """'Where is my order?'"""
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "track_order": ToolResult(
                ok=True, tool="track_order", data={"order_id": 5, "status": "preparing", "events": []}
            )
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Where is my order?",
        [
            {"tool_calls": [{"name": "track_order", "args": {"order_id": 5}}]},
            {"text": "Your order #5 is being prepared."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("track_order", {"order_id": 5}) in executor.calls
    assert ev.ORDER_STATUS in _names(events)


def test_scenario_cancel_my_order(db_available: bool, make_user) -> None:
    """'Cancel my order.'"""
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "cancel_order": ToolResult(ok=True, tool="cancel_order", data={"order_id": 5, "status": "cancelled"})
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Cancel my order",
        [
            {"tool_calls": [{"name": "cancel_order", "args": {"order_id": 5}}]},
            {"text": "Order #5 has been cancelled."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert ("cancel_order", {"order_id": 5}) in executor.calls


def test_scenario_order_like_previous(db_available: bool, make_user, pick_dish) -> None:
    """'Order something similar to my previous order.'"""
    dish = pick_dish(veg_type="veg")
    user_id = _new_user(db_available, make_user, city="Kolkata")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "search_restaurants": ToolResult(ok=True, tool="search_restaurants", data={"items": [{"id": dish.restaurant_id}]}),
            "add_to_cart": ToolResult(ok=True, tool="add_to_cart", data={"cart": {"cart_id": 1, "items": []}}),
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Order something similar to my previous order",
        [
            {"tool_calls": [{"name": "search_restaurants", "args": {"city": "Kolkata"}}]},
            {"tool_calls": [{"name": "add_to_cart", "args": {"dish_id": dish.id, "quantity": 1}}]},
            {"text": "Added a dish similar to your last order."},
        ],
        executor,
    )
    _assert_ok(result, events)
    assert [n for n, _ in executor.calls] == ["search_restaurants", "add_to_cart"]


# --- scenario 14: full human-in-the-loop ordering flow ---------------------


def test_scenario_full_order_flow_with_confirmation(
    db_available: bool, make_user, monkeypatch
) -> None:
    """End-to-end: search → add → preview → confirm → place."""
    user_id = _new_user(db_available, make_user, diet="veg", city="Mumbai")
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "search_restaurants": ToolResult(ok=True, tool="search_restaurants", data={"items": [{"id": "R001"}]}),
            "add_to_cart": ToolResult(ok=True, tool="add_to_cart", data={"cart": {"cart_id": 1, "items": []}}),
            "preview_order": ToolResult(ok=True, tool="preview_order", data=preview_payload()),
            "place_order": ToolResult(ok=True, tool="place_order", data={"order_id": 909, "status": "placed", "total_amount": 145}),
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "Order me a veg dish",
        [
            {"tool_calls": [{"name": "search_restaurants", "args": {"city": "Mumbai", "diet": "veg"}}]},
            {"tool_calls": [{"name": "add_to_cart", "args": {"dish_id": "D1", "quantity": 1}}]},
            {"tool_calls": [{"name": "preview_order", "args": {}}]},
            {"text": "Here is your order preview. Shall I place it?"},
        ],
        executor,
    )
    assert result["ok"] is True
    # A preview must pause for confirmation — never auto-place.
    assert ev.CONFIRMATION_REQUIRED in _names(events)
    assert ev.ORDER_PLACED not in _names(events)
    assert all(name != "place_order" for name, _ in executor.calls)

    pending_id = next(d for n, d in events if n == ev.CONFIRMATION_REQUIRED)["pending_id"]
    confirmation_id = next(d for n, d in events if n == ev.CONFIRMATION_REQUIRED)["confirmation_id"]

    monkeypatch.setattr(agent_runtime, "MCPToolExecutor", lambda session: executor)
    monkeypatch.setattr(agent_runtime, "open_mcp_session", lambda url, token: _FakeSession())

    confirm_events, confirm_emit = _collector()

    async def confirm():
        return await agent_runtime.confirm_pending(
            user_id=user_id,
            conversation_id=conv,
            pending_id=pending_id,
            token="test-token",
            emit=confirm_emit,
        )

    outcome = asyncio.run(confirm())
    assert outcome["ok"] is True
    assert ev.ORDER_PLACED in _names(confirm_events)
    assert ("place_order", {"confirmation_id": confirmation_id}) in executor.calls


def test_scenario_autonomous_placement_is_blocked(db_available: bool, make_user) -> None:
    """An LLM attempt to place an order without a preview is refused."""
    user_id = _new_user(db_available, make_user)
    conv = _conversation_for(user_id)
    executor = RecordingExecutor(
        responses={
            "place_order": ToolResult(ok=True, tool="place_order", data={"order_id": 1, "status": "placed"})
        }
    )
    result, events = _run_turn(
        user_id,
        conv,
        "just place it now",
        [
            {"tool_calls": [{"name": "place_order", "args": {"confirmation_id": "self"}}]},
            {"text": "I can't place an order without your confirmation."},
        ],
        executor,
    )
    assert result["ok"] is True
    assert all(name != "place_order" for name, _ in executor.calls)
    blocked = [d for n, d in events if n == ev.TOOL_COMPLETED and d.get("blocked")]
    assert blocked
    assert ev.ORDER_PLACED not in _names(events)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
