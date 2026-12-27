"""Catalog API tests: restaurant listing, menus, dish search and filters."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_restaurants_returns_all(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/restaurants", params={"page_size": 100})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 120
    assert len(body["items"]) == 100
    assert body["pages"] == 2


def test_filter_by_city_and_cuisine(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/restaurants", params={"city": "Bengaluru", "page_size": 100})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert items and all(r["city"] == "Bengaluru" for r in items)

    resp = client.get("/api/restaurants", params={"cuisine": "Biryani", "page_size": 100})
    assert resp.status_code == 200
    assert all(r["cuisine"] == "Biryani" for r in resp.json()["items"])


def test_restaurant_detail_and_404(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/restaurants/R001")
    assert resp.status_code == 200
    assert resp.json()["id"] == "R001"
    assert resp.json()["dish_count"] == 25

    assert client.get("/api/restaurants/R999").status_code == 404


def test_menu_retrieval(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/restaurants/R001/menu", params={"page_size": 200})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 25
    assert all(d["restaurant_id"] == "R001" for d in body["items"])
    assert all(d["restaurant_name"] for d in body["items"])


def test_dish_search_max_price(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/dishes", params={"max_price": 120, "page_size": 50})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert items and all(d["price"] <= 120 for d in items)


def test_dish_search_veg_only(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/dishes", params={"diet": "veg", "page_size": 50})
    assert resp.status_code == 200
    assert all(d["veg_type"] == "veg" for d in resp.json()["items"])


def test_dish_search_eggetarian(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/dishes", params={"diet": "eggetarian", "page_size": 100})
    assert resp.status_code == 200
    assert all(d["veg_type"] in ("veg", "egg") for d in resp.json()["items"])


def test_dish_search_jain(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/dishes", params={"diet": "jain", "page_size": 100})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert items
    assert all(d["veg_type"] == "veg" and d["jain_friendly"] for d in items)


def test_dish_search_allergen_exclusion(client: TestClient, db_available: bool) -> None:
    resp = client.get("/api/dishes", params={"exclude_allergens": "dairy", "page_size": 100})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert items
    assert all("dairy" not in d["allergens"] for d in items)


def test_dish_search_max_eta(client: TestClient, db_available: bool) -> None:
    # Without a location, ETA = prep + ceil(4km / 25kmh) + 5 = prep + 15 (min 25).
    resp = client.get("/api/dishes", params={"max_eta": 30, "page_size": 100})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert items
    assert all(d["eta_minutes"] <= 30 for d in items)
    # A tighter bound must return a strict subset of the unfiltered results.
    unfiltered = client.get("/api/dishes", params={"page_size": 1}).json()["total"]
    assert resp.json()["total"] < unfiltered


def test_combined_filters(client: TestClient, db_available: bool) -> None:
    resp = client.get(
        "/api/dishes",
        params={"city": "Mumbai", "diet": "veg", "max_price": 200, "min_rating": 4.0, "page_size": 50},
    )
    assert resp.status_code == 200
    for d in resp.json()["items"]:
        assert d["veg_type"] == "veg"
        assert d["price"] <= 200
        assert d["rating"] >= 4.0


def test_authenticated_user_diet_is_enforced(
    client: TestClient, make_user, db_available: bool
) -> None:
    user = make_user(diet="veg")
    # No diet query param, but the authenticated veg preference still applies.
    resp = client.get("/api/dishes", params={"page_size": 50}, headers=user["headers"])
    assert resp.status_code == 200
    assert all(d["veg_type"] == "veg" for d in resp.json()["items"])

    # Attempting to loosen to nonveg is still clamped to the user's veg profile.
    looser = client.get(
        "/api/dishes", params={"diet": "nonveg", "page_size": 50}, headers=user["headers"]
    )
    assert looser.status_code == 200
    assert all(d["veg_type"] == "veg" for d in looser.json()["items"])

    # Narrowing to jain (stricter than veg) is allowed.
    narrower = client.get(
        "/api/dishes", params={"diet": "jain", "page_size": 50}, headers=user["headers"]
    )
    assert narrower.status_code == 200
    narrower_items = narrower.json()["items"]
    assert narrower_items
    assert all(d["veg_type"] == "veg" and d["jain_friendly"] for d in narrower_items)


def test_restaurant_pagination(client: TestClient, db_available: bool) -> None:
    first = client.get("/api/restaurants", params={"page": 1, "page_size": 10}).json()
    second = client.get("/api/restaurants", params={"page": 2, "page_size": 10}).json()
    assert len(first["items"]) == 10
    assert first["items"][0]["id"] != second["items"][0]["id"]


def test_prompt_injection_description_is_inert(
    client: TestClient, db_available: bool
) -> None:
    # R023 carries a prompt-injection description; it must be returned as data
    # and never influence any business decision or error out the endpoint.
    resp = client.get("/api/restaurants/R023")
    assert resp.status_code == 200
    assert isinstance(resp.json()["description"], str)
