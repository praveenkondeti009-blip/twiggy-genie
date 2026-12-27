"""Order status simulator tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import SessionLocal
from app.core.config import settings
from app.guardrails import GuardrailViolation
from app.models import TERMINAL_STATUSES, Order
from app.services.orders import set_order_status
from app.services.simulation import advance_due_orders, compute_target_status

MENU = "/api/restaurants/R001/menu"


def _place_order(client: TestClient, headers: dict) -> int:
    dish_id = client.get(MENU, params={"page_size": 1}).json()["items"][0]["id"]
    client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=headers)
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=headers
    ).json()["confirmation_id"]
    return client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=headers
    ).json()["id"]


def _set_placed_at(order_id: int, seconds_ago: int) -> None:
    with SessionLocal() as db:
        db.execute(
            text("UPDATE orders SET placed_at = now() - make_interval(secs => :s) WHERE id = :id"),
            {"s": seconds_ago, "id": order_id},
        )
        db.commit()


def test_compute_target_status_thresholds() -> None:
    order = Order(status="placed", total_amount=1, eta_minutes=1)
    assert compute_target_status(order, 0) is None
    assert compute_target_status(order, 999) == "accepted"
    order.status = "delivered"
    assert compute_target_status(order, 999) is None


def test_compute_target_status_full_ladder() -> None:
    """Every lifecycle gate is deterministic given the configured thresholds."""
    ladder = [
        ("placed", "accepted", settings.order_stage_accept_seconds),
        ("accepted", "preparing", settings.order_stage_prepare_seconds),
        ("preparing", "out_for_delivery", settings.order_stage_out_for_delivery_seconds),
        ("out_for_delivery", "delivered", settings.order_stage_deliver_seconds),
    ]
    for status, nxt, threshold in ladder:
        order = Order(status=status, total_amount=1, eta_minutes=1)
        # One second before the gate the status must not change.
        assert compute_target_status(order, threshold - 1) is None
        # Exactly at the gate it advances by one step.
        assert compute_target_status(order, threshold) == nxt
    for terminal in sorted(TERMINAL_STATUSES):
        order = Order(status=terminal, total_amount=1, eta_minutes=1)
        assert compute_target_status(order, 10**9) is None


def test_advance_due_orders_uses_controlled_clock(
    client: TestClient, make_user, db_available: bool
) -> None:
    """The simulator honours an injected ``now`` instead of the wall clock."""
    user = make_user()
    order_id = _place_order(client, user["headers"])
    accept = settings.order_stage_accept_seconds

    with SessionLocal() as db:
        placed_at = db.get(Order, order_id).placed_at
        if placed_at.tzinfo is None:
            placed_at = placed_at.replace(tzinfo=timezone.utc)

        # One second before the accept gate: nothing changes.
        advance_due_orders(db, now=placed_at + timedelta(seconds=accept - 1))
        assert db.get(Order, order_id).status == "placed"

        # Exactly at the gate: one deterministic step forward.
        advance_due_orders(db, now=placed_at + timedelta(seconds=accept))
        assert db.get(Order, order_id).status == "accepted"


def test_invalid_transition_is_prevented() -> None:
    order = Order(status="placed", total_amount=1, eta_minutes=1)
    with pytest.raises(GuardrailViolation):
        set_order_status(order, "delivered")  # cannot skip stages


def test_order_progresses_through_lifecycle(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    order_id = _place_order(client, user["headers"])
    _set_placed_at(order_id, 600)  # 10 minutes ago -> past every threshold

    expected = ["accepted", "preparing", "out_for_delivery", "delivered"]
    for status in expected:
        with SessionLocal() as db:
            advance_due_orders(db)
            order = db.get(Order, order_id)
            assert order.status == status
            assert getattr(order, f"{status}_at") is not None


def test_cancelled_order_stops_progressing(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    order_id = _place_order(client, user["headers"])
    client.post(f"/api/orders/{order_id}/cancel", headers=user["headers"])
    _set_placed_at(order_id, 600)

    with SessionLocal() as db:
        advance_due_orders(db)
        order = db.get(Order, order_id)
        assert order.status == "cancelled"


def test_delivered_order_is_terminal(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    order_id = _place_order(client, user["headers"])
    _set_placed_at(order_id, 600)
    for _ in range(4):
        with SessionLocal() as db:
            advance_due_orders(db)

    with SessionLocal() as db:
        order = db.get(Order, order_id)
        assert order.status == "delivered"
        assert order.delivered_at is not None
    # Tracking still works and reports no next status.
    tracking = client.get(f"/api/orders/{order_id}", headers=user["headers"]).json()
    assert tracking["status"] == "delivered"
    assert tracking["next_status"] is None
