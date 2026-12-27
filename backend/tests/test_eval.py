"""Phase 3 evaluation-token endpoint tests: contract, isolation and validation.

The endpoint must mint a fresh, isolated user for every request (no credentials),
store the supplied profile fields, and return a bearer token usable with ``/mcp``.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import decode_access_token
from app.db.session import SessionLocal
from app.models import User

EVAL_URL = "/api/eval/token"


def _request_token(client: TestClient, created_eval_users: list, **payload) -> tuple[str, int]:
    """POST the exact contract, assert the shape and track the user for cleanup."""
    resp = client.post(EVAL_URL, json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"token"}, body  # exactly one documented field
    token = body["token"]
    user_id = int(decode_access_token(token)["sub"])
    created_eval_users.append(user_id)
    return token, user_id


def _first_veg_dish(client: TestClient, restaurant_id: str = "R001") -> str:
    items = client.get(
        f"/api/restaurants/{restaurant_id}/menu", params={"page_size": 200}
    ).json()["items"]
    return next(d["id"] for d in items if d["veg_type"] == "veg")


def test_eval_token_contract_and_profile(
    client: TestClient, created_eval_users: list, db_available: bool
) -> None:
    token, user_id = _request_token(
        client,
        created_eval_users,
        diet="veg",
        allergens=["peanut"],
        city="Hyderabad",
        budget=500,
    )
    with SessionLocal() as db:
        user = db.get(User, user_id)
    assert user is not None
    assert user.diet == "veg"
    assert user.city == "Hyderabad"
    assert user.budget == 500
    assert user.allergens == ["peanut"]
    # The token is a directly usable bearer token for this exact user.
    assert decode_access_token(token)["sub"] == str(user_id)


def test_eval_token_creates_fresh_isolated_user(
    client: TestClient, created_eval_users: list, db_available: bool
) -> None:
    _, first = _request_token(client, created_eval_users, diet="veg")
    _, second = _request_token(client, created_eval_users, diet="veg")
    assert first != second
    with SessionLocal() as db:
        assert db.get(User, first) is not None
        assert db.get(User, second) is not None


def test_eval_token_fields_are_optional(
    client: TestClient, created_eval_users: list, db_available: bool
) -> None:
    _, user_id = _request_token(client, created_eval_users)
    with SessionLocal() as db:
        user = db.get(User, user_id)
    assert user.diet is None and user.city is None and user.budget is None
    assert user.allergens == []


def test_eval_token_allergens_are_normalised(
    client: TestClient, created_eval_users: list, db_available: bool
) -> None:
    _, user_id = _request_token(
        client, created_eval_users, allergens=["Peanut", " peanuts ", "Milk"]
    )
    with SessionLocal() as db:
        user = db.get(User, user_id)
    assert user.allergens == ["dairy", "peanut"]


def test_eval_token_rejects_invalid_diet(client: TestClient, db_available: bool) -> None:
    assert client.post(EVAL_URL, json={"diet": "keto"}).status_code == 422


def test_eval_token_rejects_negative_budget(client: TestClient, db_available: bool) -> None:
    assert client.post(EVAL_URL, json={"budget": -5}).status_code == 422


def test_eval_token_rejects_overlong_city(client: TestClient, db_available: bool) -> None:
    assert client.post(EVAL_URL, json={"city": "x" * 65}).status_code == 422


def test_eval_users_have_independent_carts(
    client: TestClient, created_eval_users: list, db_available: bool
) -> None:
    token_a, _ = _request_token(client, created_eval_users, diet="veg", budget=100000)
    token_b, _ = _request_token(client, created_eval_users, diet="veg", budget=100000)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    dish_id = _first_veg_dish(client)
    added = client.post(
        "/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=headers_a
    )
    assert added.status_code == 201, added.text

    # User B never sees user A's cart.
    assert client.get("/api/cart", headers=headers_b).json()["items"] == []
    assert len(client.get("/api/cart", headers=headers_a).json()["items"]) == 1


def test_eval_token_rate_limit(
    client: TestClient,
    created_eval_users: list,
    db_available: bool,
    monkeypatch,
) -> None:
    from app.api import eval as eval_api

    monkeypatch.setattr(eval_api, "_rate_buckets", {})
    monkeypatch.setattr(eval_api.settings, "eval_token_rate_limit_per_minute", 2)

    first = client.post(EVAL_URL, json={})
    second = client.post(EVAL_URL, json={})
    assert first.status_code == 200 and second.status_code == 200
    for resp in (first, second):
        created_eval_users.append(int(decode_access_token(resp.json()["token"])["sub"]))

    denied = client.post(EVAL_URL, json={})
    assert denied.status_code == 429
