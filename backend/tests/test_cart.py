"""Cart API tests: add/update/remove/clear, isolation and guardrails."""

from __future__ import annotations

from fastapi.testclient import TestClient

R001_MENU = "/api/restaurants/R001/menu"


def _menu_ids(client: TestClient) -> list[str]:
    items = client.get(R001_MENU, params={"page_size": 200}).json()["items"]
    return [d["id"] for d in items]


def test_cart_requires_authentication(client: TestClient, db_available: bool) -> None:
    assert client.get("/api/cart").status_code == 401


def test_add_and_view_cart(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    dish_id = _menu_ids(client)[0]
    resp = client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 2}, headers=user["headers"])
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["restaurant_id"] == "R001"
    assert body["item_count"] == 2
    assert body["subtotal"] == body["items"][0]["unit_price"] * 2
    assert body["total_amount"] == body["subtotal"] + body["delivery_fee"] + body["platform_fee"] + body["tax_amount"]

    view = client.get("/api/cart", headers=user["headers"]).json()
    assert view["item_count"] == 2


def test_increase_quantity_by_readding(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    dish_id = _menu_ids(client)[0]
    client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=user["headers"])
    resp = client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 2}, headers=user["headers"])
    assert resp.status_code == 201
    assert resp.json()["item_count"] == 3


def test_update_quantity(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    dish_id = _menu_ids(client)[0]
    client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=user["headers"])
    resp = client.patch(f"/api/cart/items/{dish_id}", json={"quantity": 5}, headers=user["headers"])
    assert resp.status_code == 200
    assert resp.json()["item_count"] == 5


def test_replace_dish(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    first, second = _menu_ids(client)[:2]
    client.post("/api/cart/items", json={"dish_id": first, "quantity": 1}, headers=user["headers"])
    resp = client.patch(
        f"/api/cart/items/{first}", json={"new_dish_id": second}, headers=user["headers"]
    )
    assert resp.status_code == 200
    ids = [i["dish_id"] for i in resp.json()["items"]]
    assert second in ids and first not in ids


def test_remove_and_clear(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    ids = _menu_ids(client)[:2]
    for dish_id in ids:
        client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=user["headers"])
    resp = client.delete(f"/api/cart/items/{ids[0]}", headers=user["headers"])
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 1

    cleared = client.delete("/api/cart", headers=user["headers"])
    assert cleared.status_code == 200
    assert cleared.json()["items"] == []
    assert cleared.json()["restaurant_id"] is None


def test_invalid_quantity_rejected(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    dish_id = _menu_ids(client)[0]
    assert client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 0}, headers=user["headers"]).status_code == 422
    assert client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 999}, headers=user["headers"]).status_code == 422


def test_closed_restaurant_rejected(client: TestClient, make_user, pick_dish, db_available: bool) -> None:
    user = make_user()
    dish = pick_dish(require_open=False)
    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "restaurant_closed"


def test_allergen_rejected(client: TestClient, make_user, pick_dish, db_available: bool) -> None:
    user = make_user(allergens=["dairy"])
    dish = pick_dish(allergen="dairy")
    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "allergen"


def test_veg_user_rejects_non_veg(client: TestClient, make_user, pick_dish, db_available: bool) -> None:
    user = make_user(diet="veg")
    dish = pick_dish(veg_type="nonveg")
    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "diet"


def test_veg_user_rejects_egg(client: TestClient, make_user, pick_dish, db_available: bool) -> None:
    user = make_user(diet="veg")
    dish = pick_dish(veg_type="egg")
    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "diet"


def test_jain_user_rejects_non_jain_veg(client: TestClient, make_user, pick_dish, db_available: bool) -> None:
    user = make_user(diet="jain")
    dish = pick_dish(veg_type="veg", jain_friendly=False)
    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "diet"


def test_eggetarian_rejects_non_veg(client: TestClient, make_user, pick_dish, db_available: bool) -> None:
    user = make_user(diet="eggetarian")
    dish = pick_dish(veg_type="nonveg")
    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "diet"


def test_restaurant_mismatch_rejected(client: TestClient, make_user, pick_dish, db_available: bool) -> None:
    user = make_user()
    dish_a = _menu_ids(client)[0]  # R001
    dish_b = pick_dish(restaurant_id="R002").id
    client.post("/api/cart/items", json={"dish_id": dish_a, "quantity": 1}, headers=user["headers"])
    resp = client.post("/api/cart/items", json={"dish_id": dish_b, "quantity": 1}, headers=user["headers"])
    assert resp.status_code == 409
    assert resp.json()["code"] == "cart_restaurant_mismatch"


def test_cross_user_isolation(client: TestClient, make_user, db_available: bool) -> None:
    user_a = make_user()
    user_b = make_user()
    dish_id = _menu_ids(client)[0]
    client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 3}, headers=user_a["headers"])

    cart_b = client.get("/api/cart", headers=user_b["headers"]).json()
    assert cart_b["items"] == []
    assert cart_b["item_count"] == 0
