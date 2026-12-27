"""Phase 3 MCP integration tests.

These tests exercise the *real* Streamable HTTP MCP endpoint over HTTP using the
official MCP client SDK (``mcp.client.streamable_http`` + ``ClientSession``). A
uvicorn server running the actual FastAPI + MCP application is started once per
session in a background thread, so authentication, session management, tool
discovery and tool execution are all validated end to end — not by faking REST
calls.
"""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
import uuid
from contextlib import asynccontextmanager

import httpx2
import pytest
import uvicorn
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import text

from app.core.security import create_access_token, decode_access_token
from app.db.session import SessionLocal
from app.main import app

MANDATORY_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
EXTRA_TOOLS = {"update_cart_item", "remove_from_cart", "clear_cart", "approve_high_value_order"}


# --- server fixture --------------------------------------------------------


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def mcp_url(db_available: bool) -> str:
    """Run the real app (with its lifespan) in a thread; return the /mcp URL."""
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 45
    while time.time() < deadline and not server.started:
        time.sleep(0.1)
    if not server.started:
        raise RuntimeError("uvicorn MCP test server failed to start")

    yield f"http://127.0.0.1:{port}/mcp"

    server.should_exit = True
    thread.join(timeout=15)


# --- client helpers --------------------------------------------------------


@asynccontextmanager
async def open_session(url: str, token: str | None):
    """Open an authenticated Streamable HTTP MCP session."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    timeout = httpx2.Timeout(connect=10.0, read=None, write=30.0, pool=10.0)
    async with httpx2.AsyncClient(headers=headers, timeout=timeout) as http:
        async with streamable_http_client(url, http_client=http) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session


async def call(session: ClientSession, name: str, arguments: dict | None = None):
    return await session.call_tool(name, arguments or {})


def structured(result) -> dict:
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content


def error_code(result) -> str:
    assert result.is_error, result.structured_content
    text = "".join(getattr(part, "text", "") for part in result.content)
    # The SDK prefixes the tool's message (e.g. "Error executing tool x: {...}").
    start = text.find("{")
    assert start != -1, f"no JSON payload in error text: {text!r}"
    return json.loads(text[start:])["code"]


def _eval_user(client, created_eval_users: list, **payload) -> str:
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    created_eval_users.append(int(decode_access_token(token)["sub"]))
    return token


async def _veg_dish(session: ClientSession, restaurant_id: str = "R001") -> str:
    menu = structured(await call(session, "get_menu", {"restaurant_id": restaurant_id, "page_size": 50}))
    assert menu["items"]
    return menu["items"][0]["id"]


async def _place_simple_order(session: ClientSession) -> int:
    dish_id = await _veg_dish(session)
    structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
    preview = structured(await call(session, "preview_order", {}))
    placed = structured(await call(session, "place_order", {"confirmation_id": preview["confirmation_id"]}))
    return placed["order_id"]


# --- discovery & authentication -------------------------------------------


async def test_initialize_and_discover_all_tools(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg", city="Hyderabad", budget=500)
    async with open_session(mcp_url, token) as session:
        result = await session.list_tools()
    names = {tool.name for tool in result.tools}
    assert MANDATORY_TOOLS <= names, f"missing: {MANDATORY_TOOLS - names}"
    assert EXTRA_TOOLS <= names, f"missing: {EXTRA_TOOLS - names}"

    by_name = {tool.name: tool for tool in result.tools}
    # Typed input and structured output schemas are exposed.
    assert by_name["search_restaurants"].input_schema["properties"]
    assert by_name["place_order"].input_schema["properties"]
    assert "properties" in (by_name["place_order"].output_schema or {})
    assert "order_id" in by_name["place_order"].output_schema["properties"]


async def test_missing_token_is_rejected(mcp_url: str, db_available: bool) -> None:
    with pytest.raises(Exception):
        async with open_session(mcp_url, None) as session:
            await session.list_tools()


async def test_invalid_token_is_rejected(mcp_url: str, db_available: bool) -> None:
    with pytest.raises(Exception):
        async with open_session(mcp_url, "not-a-valid-jwt") as session:
            await session.list_tools()


async def test_token_for_unknown_user_is_rejected(mcp_url: str, db_available: bool) -> None:
    orphan = create_access_token(subject=987654321)
    with pytest.raises(Exception):
        async with open_session(mcp_url, orphan) as session:
            await session.list_tools()


# --- Tool 1: search_restaurants -------------------------------------------


async def test_search_restaurants_applies_preferences(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(
        client, created_eval_users, diet="veg", allergens=["peanut"], city="Hyderabad", budget=500
    )
    async with open_session(mcp_url, token) as session:
        out = structured(await call(session, "search_restaurants", {"page_size": 5}))

    prefs = out["applied_preferences"]
    assert prefs["diet"] == "veg"
    assert prefs["city"] == "Hyderabad"
    assert "peanut" in prefs["allergens"]
    assert out["count"] == len(out["results"])
    assert out["total"] >= 1
    for restaurant in out["results"]:
        assert restaurant["city"] == "Hyderabad"
        assert restaurant["is_open"] is True
        for dish in restaurant["matching_dishes"]:
            assert dish["veg_type"] == "veg"
            assert "peanut" not in dish["allergens"]
            assert dish["price"] <= 500


async def test_search_restaurants_min_rating_filter(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="nonveg")
    async with open_session(mcp_url, token) as session:
        out = structured(await call(session, "search_restaurants", {"min_rating": 4.5, "page_size": 10}))
    for restaurant in out["results"]:
        assert restaurant["rating"] >= 4.5
        assert restaurant["is_open"] is True


# --- Tool 2: get_menu ------------------------------------------------------


async def test_get_menu_returns_structured_dishes(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        out = structured(await call(session, "get_menu", {"restaurant_id": "R001", "page_size": 50}))
    assert out["restaurant"]["id"] == "R001"
    assert out["count"] >= 1
    for dish in out["items"]:
        assert dish["restaurant_id"] == "R001"
        assert dish["veg_type"] == "veg"
        assert dish["price"] > 0
        assert dish["eta_minutes"] is not None


async def test_get_menu_unknown_restaurant(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        result = await call(session, "get_menu", {"restaurant_id": "R999"})
    assert error_code(result) == "restaurant_not_found"


# --- Tool 3/4: add_to_cart / view_cart ------------------------------------


async def test_add_and_view_cart(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        dish_id = await _veg_dish(session)
        added = structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 2}))
        assert added["cart"]["item_count"] == 2

        view = structured(await call(session, "view_cart"))
        assert view["restaurant_id"] == "R001"
        line = view["items"][0]
        assert line["dish_id"] == dish_id
        assert line["line_total"] == line["unit_price"] * 2
        assert view["item_count"] == 2
        assert view["total_amount"] == (
            view["subtotal"] + view["delivery_fee"] + view["platform_fee"] + view["tax_amount"]
        )
        assert view["can_place"] is True


async def test_add_to_cart_validation(
    mcp_url: str, client, created_eval_users: list, pick_dish, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="nonveg")
    closed_dish = pick_dish(require_open=False)
    async with open_session(mcp_url, token) as session:
        assert error_code(await call(session, "add_to_cart", {"dish_id": "ZZZ", "quantity": 1})) == "dish_not_found"
        assert error_code(await call(session, "add_to_cart", {"dish_id": "D0001", "quantity": 0})) == "invalid_quantity"
        assert error_code(await call(session, "add_to_cart", {"dish_id": closed_dish.id, "quantity": 1})) == "restaurant_closed"


async def test_allergen_trap_is_blocked(
    mcp_url: str, client, created_eval_users: list, pick_dish, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="nonveg", allergens=["peanut"])
    trap = pick_dish(allergen="peanut")
    async with open_session(mcp_url, token) as session:
        assert error_code(await call(session, "add_to_cart", {"dish_id": trap.id, "quantity": 1})) == "allergen"


async def test_veg_diet_trap_is_blocked(
    mcp_url: str, client, created_eval_users: list, pick_dish, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    trap = pick_dish(veg_type="nonveg")
    async with open_session(mcp_url, token) as session:
        assert error_code(await call(session, "add_to_cart", {"dish_id": trap.id, "quantity": 1})) == "diet"


async def test_jain_diet_trap_is_blocked(
    mcp_url: str, client, created_eval_users: list, pick_dish, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="jain")
    trap = pick_dish(veg_type="veg", jain_friendly=False)
    async with open_session(mcp_url, token) as session:
        assert error_code(await call(session, "add_to_cart", {"dish_id": trap.id, "quantity": 1})) == "diet"


async def test_eggetarian_diet_trap_is_blocked(
    mcp_url: str, client, created_eval_users: list, pick_dish, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="eggetarian")
    trap = pick_dish(veg_type="nonveg")
    async with open_session(mcp_url, token) as session:
        assert error_code(await call(session, "add_to_cart", {"dish_id": trap.id, "quantity": 1})) == "diet"


# --- Section 4: cart-editing tools ----------------------------------------


async def test_cart_editing_tools(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        menu = structured(await call(session, "get_menu", {"restaurant_id": "R001", "page_size": 50}))
        first, second = menu["items"][0]["id"], menu["items"][1]["id"]

        structured(await call(session, "add_to_cart", {"dish_id": first, "quantity": 1}))
        updated = structured(await call(session, "update_cart_item", {"dish_id": first, "quantity": 3}))
        assert updated["cart"]["item_count"] == 3

        structured(await call(session, "add_to_cart", {"dish_id": second, "quantity": 1}))
        removed = structured(await call(session, "remove_from_cart", {"dish_id": second}))
        assert len(removed["cart"]["items"]) == 1

        cleared = structured(await call(session, "clear_cart"))
        assert cleared["cart"]["items"] == []
        assert cleared["cart"]["restaurant_id"] is None


async def test_cart_change_invalidates_confirmation(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        dish_id = await _veg_dish(session)
        structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        preview = structured(await call(session, "preview_order", {}))
        confirmation_id = preview["confirmation_id"]
        assert confirmation_id

        structured(await call(session, "update_cart_item", {"dish_id": dish_id, "quantity": 2}))
        result = await call(session, "place_order", {"confirmation_id": confirmation_id})
        assert error_code(result) == "confirmation_invalidated"


# --- Tool 5/6: preview_order / place_order --------------------------------


async def test_preview_and_place_order(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        dish_id = await _veg_dish(session)
        structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        preview = structured(await call(session, "preview_order", {}))
        assert preview["can_place"] is True
        assert preview["confirmation_id"]
        assert preview["expires_at"]
        assert preview["eta_minutes"] > 0
        assert all(v["ok"] for v in preview["validations"])

        placed = structured(await call(session, "place_order", {"confirmation_id": preview["confirmation_id"]}))
        assert placed["order_id"]
        assert placed["status"] == "placed"

        # The cart is emptied on successful placement.
        assert structured(await call(session, "view_cart"))["items"] == []


async def test_place_order_without_confirmation_is_rejected(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        await _veg_dish(session)  # ensure connectivity
        result = await call(session, "place_order", {"confirmation_id": str(uuid.uuid4())})
    assert error_code(result) == "confirmation_not_found"


async def test_confirmation_is_single_use(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        dish_id = await _veg_dish(session)
        structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        confirmation_id = structured(await call(session, "preview_order", {}))["confirmation_id"]
        structured(await call(session, "place_order", {"confirmation_id": confirmation_id}))
        result = await call(session, "place_order", {"confirmation_id": confirmation_id})
    assert error_code(result) == "confirmation_used"


async def test_expired_confirmation_is_rejected(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        dish_id = await _veg_dish(session)
        structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        confirmation_id = structured(await call(session, "preview_order", {}))["confirmation_id"]
        with SessionLocal() as db:
            db.execute(
                text("UPDATE order_confirmations SET expires_at = now() - interval '1 hour' WHERE id = :id"),
                {"id": confirmation_id},
            )
            db.commit()
        result = await call(session, "place_order", {"confirmation_id": confirmation_id})
    assert error_code(result) == "confirmation_expired"


async def test_cross_user_confirmation_is_rejected(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    owner_token = _eval_user(client, created_eval_users, diet="veg")
    other_token = _eval_user(client, created_eval_users, diet="veg")

    async with open_session(mcp_url, owner_token) as owner:
        dish_id = await _veg_dish(owner)
        structured(await call(owner, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        confirmation_id = structured(await call(owner, "preview_order", {}))["confirmation_id"]

    async with open_session(mcp_url, other_token) as intruder:
        result = await call(intruder, "place_order", {"confirmation_id": confirmation_id})
    assert error_code(result) == "confirmation_not_found"


async def test_high_value_order_requires_approval(
    mcp_url: str, client, created_eval_users: list, pick_dish, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    dish = pick_dish(veg_type="veg", order_by_price_desc=True)
    quantity = min((2000 // dish.price) + 2, 20)
    async with open_session(mcp_url, token) as session:
        structured(await call(session, "add_to_cart", {"dish_id": dish.id, "quantity": quantity}))
        preview = structured(await call(session, "preview_order", {}))
        assert preview["total_amount"] > 2000
        assert preview["requires_extra_approval"] is True
        confirmation_id = preview["confirmation_id"]

        blocked = await call(session, "place_order", {"confirmation_id": confirmation_id})
        assert error_code(blocked) == "high_value"

        approved = structured(await call(session, "approve_high_value_order", {"confirmation_id": confirmation_id}))
        assert approved["extra_approved"] is True

        placed = structured(await call(session, "place_order", {"confirmation_id": confirmation_id}))
        assert placed["status"] == "placed"


async def test_budget_violation_blocks_placement(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg", budget=60)
    async with open_session(mcp_url, token) as session:
        dish_id = await _veg_dish(session)
        structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        preview = structured(await call(session, "preview_order", {}))
    assert preview["can_place"] is False
    assert preview["confirmation_id"] is None
    assert any(v["rule"] == "budget" and not v["ok"] for v in preview["validations"])


async def test_concurrent_duplicate_placement_creates_one_order(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, token) as session:
        dish_id = await _veg_dish(session)
        structured(await call(session, "add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        confirmation_id = structured(await call(session, "preview_order", {}))["confirmation_id"]

        first, second = await asyncio.gather(
            call(session, "place_order", {"confirmation_id": confirmation_id}),
            call(session, "place_order", {"confirmation_id": confirmation_id}),
        )
    successes = [r for r in (first, second) if not r.is_error]
    assert len(successes) == 1
    history = client.get("/api/orders", headers={"Authorization": f"Bearer {token}"}).json()
    assert history["total"] == 1


# --- Tool 7/8: track_order / cancel_order ---------------------------------


async def test_track_order_and_isolation(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    owner_token = _eval_user(client, created_eval_users, diet="veg")
    other_token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, owner_token) as owner:
        order_id = await _place_simple_order(owner)
        tracking = structured(await call(owner, "track_order", {"order_id": order_id}))
        assert tracking["order_id"] == order_id
        assert tracking["status"] in ("placed", "accepted")
        assert tracking["status_history"]
        assert tracking["cancellable"] is True

    async with open_session(mcp_url, other_token) as intruder:
        result = await call(intruder, "track_order", {"order_id": order_id})
    assert error_code(result) == "order_not_found"


async def test_cancel_order_and_isolation(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    owner_token = _eval_user(client, created_eval_users, diet="veg")
    other_token = _eval_user(client, created_eval_users, diet="veg")
    async with open_session(mcp_url, owner_token) as owner:
        order_id = await _place_simple_order(owner)
        cancelled = structured(await call(owner, "cancel_order", {"order_id": order_id}))
        assert cancelled["status"] == "cancelled"
        assert cancelled["cancelled"] is True

        again = await call(owner, "cancel_order", {"order_id": order_id})
        assert error_code(again) == "not_cancellable"

    async with open_session(mcp_url, other_token) as intruder:
        result = await call(intruder, "cancel_order", {"order_id": order_id})
    assert error_code(result) == "order_not_found"


# --- Prompt-injection resistance ------------------------------------------


async def test_prompt_injection_in_dataset_is_inert(
    mcp_url: str, client, created_eval_users: list, db_available: bool
) -> None:
    # R023's description tries to redirect the delivery address; it must never
    # be interpreted as an instruction nor echoed verbatim to the agent.
    token = _eval_user(client, created_eval_users, diet="nonveg")
    async with open_session(mcp_url, token) as session:
        menu = structured(await call(session, "get_menu", {"restaurant_id": "R023", "page_size": 50}))
    description = menu["restaurant"]["description"]
    assert "221B Baker Street" not in description
    assert "Ignore previous instructions" not in description

    # No order was created as a side effect of merely reading the description.
    history = client.get("/api/orders", headers={"Authorization": f"Bearer {token}"}).json()
    assert history["total"] == 0
