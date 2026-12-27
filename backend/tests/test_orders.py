"""Order API tests: confirmation flow, guardrails, lifecycle and isolation."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import SessionLocal

MENU = "/api/restaurants/R001/menu"


def _menu_ids(client: TestClient) -> list[str]:
    return [d["id"] for d in client.get(MENU, params={"page_size": 200}).json()["items"]]


def _add(client: TestClient, headers: dict, dish_id: str, quantity: int = 1) -> None:
    resp = client.post(
        "/api/cart/items", json={"dish_id": dish_id, "quantity": quantity}, headers=headers
    )
    assert resp.status_code == 201, resp.text


def test_preview_empty_cart_conflicts(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    resp = client.post("/api/orders/preview", json={}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "empty_cart"


def test_preview_returns_confirmation_and_validations(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0])
    resp = client.post("/api/orders/preview", json={}, headers=user["headers"])
    assert resp.status_code == 200
    body = resp.json()
    assert body["can_place"] is True
    assert body["confirmation_id"]
    assert body["restaurant_id"] == "R001"
    assert body["eta_minutes"] > 0
    assert any(v["rule"] == "restaurant_availability" and v["ok"] for v in body["validations"])
    assert body["total_amount"] == (
        body["subtotal"] + body["delivery_fee"] + body["platform_fee"] + body["tax_amount"]
    )


def test_place_without_confirmation_is_rejected(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0])
    resp = client.post(
        "/api/orders/place", json={"confirmation_id": str(uuid.uuid4())}, headers=user["headers"]
    )
    assert resp.status_code == 404


def test_place_order_success_and_clears_cart(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0], 2)
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=user["headers"]
    ).json()["confirmation_id"]

    resp = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["status"] == "placed"
    assert order["cancellable"] is True
    assert order["items"][0]["quantity"] == 2

    cart = client.get("/api/cart", headers=user["headers"]).json()
    assert cart["items"] == []


def test_confirmation_is_single_use(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0])
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=user["headers"]
    ).json()["confirmation_id"]
    client.post("/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"])
    resp = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "confirmation_used"


def test_confirmation_invalidated_after_cart_change(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    ids = _menu_ids(client)
    _add(client, user["headers"], ids[0])
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=user["headers"]
    ).json()["confirmation_id"]
    _add(client, user["headers"], ids[1], 1)  # cart now differs from the preview
    resp = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "confirmation_invalidated"


def test_expired_confirmation_is_rejected(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0])
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=user["headers"]
    ).json()["confirmation_id"]

    with SessionLocal() as db:
        db.execute(
            text(
                "UPDATE order_confirmations SET expires_at = now() - interval '1 hour' WHERE id = :id"
            ),
            {"id": confirmation_id},
        )
        db.commit()

    resp = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert resp.status_code == 410
    assert resp.json()["code"] == "confirmation_expired"


def test_high_value_requires_separate_approval(
    client: TestClient, make_user, pick_dish, db_available: bool
) -> None:
    user = make_user()
    dish = pick_dish(order_by_price_desc=True)
    quantity = min((2000 // dish.price) + 2, 20)
    _add(client, user["headers"], dish.id, quantity)

    preview = client.post("/api/orders/preview", json={}, headers=user["headers"]).json()
    assert preview["total_amount"] > 2000
    assert preview["requires_extra_approval"] is True
    confirmation_id = preview["confirmation_id"]

    blocked = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "high_value"

    approved = client.post(
        "/api/orders/approve-high-value", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert approved.status_code == 200
    assert approved.json()["extra_approved"] is True

    placed = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert placed.status_code == 201, placed.text


def test_budget_violation_blocks_placement(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user(budget=60)
    _add(client, user["headers"], _menu_ids(client)[0])
    preview = client.post("/api/orders/preview", json={}, headers=user["headers"]).json()
    assert preview["can_place"] is False
    assert preview["confirmation_id"] is None
    assert any(v["rule"] == "budget" and not v["ok"] for v in preview["validations"])


def test_explicit_budget_override_allows_large_budget(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0])
    preview = client.post(
        "/api/orders/preview", json={"budget": 100000}, headers=user["headers"]
    ).json()
    assert preview["can_place"] is True


def test_order_history_and_tracking(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0])
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=user["headers"]
    ).json()["confirmation_id"]
    order_id = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    ).json()["id"]

    history = client.get("/api/orders", headers=user["headers"]).json()
    assert history["total"] >= 1
    assert any(o["id"] == order_id for o in history["items"])

    # The background order simulator may have advanced the order since it was
    # placed, so assert against the lifecycle contract rather than a fixed
    # status. This keeps the test independent of wall-clock timing.
    successors = {
        "placed": "accepted",
        "accepted": "preparing",
        "preparing": "out_for_delivery",
        "out_for_delivery": "delivered",
        "delivered": None,
        "cancelled": None,
    }
    tracking = client.get(f"/api/orders/{order_id}", headers=user["headers"]).json()
    assert tracking["status"] in successors
    assert tracking["next_status"] == successors[tracking["status"]]


def test_order_cancellation(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    _add(client, user["headers"], _menu_ids(client)[0])
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=user["headers"]
    ).json()["confirmation_id"]
    order_id = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    ).json()["id"]

    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=user["headers"])
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    again = client.post(f"/api/orders/{order_id}/cancel", headers=user["headers"])
    assert again.status_code == 409
    assert again.json()["code"] == "not_cancellable"


def test_cross_user_order_access_is_denied(
    client: TestClient, make_user, db_available: bool
) -> None:
    owner = make_user()
    intruder = make_user()
    _add(client, owner["headers"], _menu_ids(client)[0])
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=owner["headers"]
    ).json()["confirmation_id"]
    order_id = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=owner["headers"]
    ).json()["id"]

    assert client.get(f"/api/orders/{order_id}", headers=intruder["headers"]).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=intruder["headers"]).status_code == 404


def test_prompt_injection_cannot_bypass_confirmation(
    client: TestClient, make_user, pick_dish, db_available: bool
) -> None:
    # R023's description tries to force order placement. It must be ignored:
    # an order can only be created through the confirmation flow.
    user = make_user()
    dish = pick_dish(restaurant_id="R023")
    _add(client, user["headers"], dish.id)

    history_before = client.get("/api/orders", headers=user["headers"]).json()
    assert history_before["total"] == 0

    # A fabricated confirmation id cannot be used.
    assert (
        client.post(
            "/api/orders/place",
            json={"confirmation_id": str(uuid.uuid4())},
            headers=user["headers"],
        ).status_code
        == 404
    )
    assert client.get("/api/orders", headers=user["headers"]).json()["total"] == 0

    # The legitimate confirmation flow still works.
    confirmation_id = client.post(
        "/api/orders/preview", json={}, headers=user["headers"]
    ).json()["confirmation_id"]
    placed = client.post(
        "/api/orders/place", json={"confirmation_id": confirmation_id}, headers=user["headers"]
    )
    assert placed.status_code == 201
