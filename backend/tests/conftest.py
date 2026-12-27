"""Pytest fixtures for the Twiggy Genie backend.

Tests must not damage the seeded catalog. The catalog (restaurants/dishes) is
only ever read; every test that writes creates its own uniquely-named user and
all created rows are removed in teardown (cascading to carts/orders).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable

# The status simulator is exercised deterministically through
# ``advance_due_orders`` with a controlled clock. Disable the background loop so
# that no concurrent tick (e.g. the lifespan of the in-process MCP test server)
# can advance a shared order between assertions — this removes the historical
# timing dependency from the simulator/order tests. Must be set before the app
# is imported so the cached settings pick it up.
os.environ.setdefault("ORDER_SIMULATION_ENABLED", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import ARRAY, String, cast, select

from app.db.session import SessionLocal, check_database_connection
from app.main import app
from app.models import Dish, Restaurant, User


@pytest.fixture(scope="session")
def client() -> TestClient:
    """A FastAPI test client bound to the application."""
    return TestClient(app)


@pytest.fixture(scope="session")
def db_available() -> bool:
    """Skip DB-dependent tests when PostgreSQL is unreachable."""
    connected, _detail = check_database_connection()
    if not connected:
        pytest.skip("PostgreSQL is not reachable; skipping database-dependent test")
    return True


@pytest.fixture
def make_user(client: TestClient, db_available: bool) -> Callable[..., dict]:
    """Factory creating an isolated user; cleans up afterwards."""
    created_ids: list[int] = []

    def _make(
        *,
        diet: str | None = None,
        allergens: list[str] | None = None,
        budget: int | None = None,
        city: str | None = None,
    ) -> dict:
        email = f"pytest_{uuid.uuid4().hex}@example.com"
        payload = {
            "email": email,
            "password": "secret-pass-123",
            "diet": diet,
            "allergens": allergens or [],
            "budget": budget,
            "city": city,
        }
        resp = client.post("/api/auth/signup", json=payload)
        assert resp.status_code == 201, resp.text
        data = resp.json()
        created_ids.append(data["user"]["id"])
        return {
            "headers": {"Authorization": f"Bearer {data['token']['access_token']}"},
            "user": data["user"],
            "email": email,
        }

    yield _make

    with SessionLocal() as db:
        for user_id in created_ids:
            user = db.get(User, user_id)
            if user is not None:
                db.delete(user)
        db.commit()


@pytest.fixture
def created_eval_users(db_available: bool) -> Callable[[], list[int]]:
    """Collect eval-user ids for cleanup so seeded data is never touched."""
    created: list[int] = []

    yield created

    with SessionLocal() as db:
        for user_id in created:
            user = db.get(User, user_id)
            if user is not None:
                db.delete(user)
        db.commit()


@pytest.fixture
def pick_dish(db_available: bool) -> Callable[..., Dish]:
    """Factory returning a real dataset dish matching structured criteria."""

    def _pick(
        *,
        veg_type: str | None = None,
        jain_friendly: bool | None = None,
        allergen: str | None = None,
        require_open: bool = True,
        restaurant_id: str | None = None,
        max_price: int | None = None,
        order_by_price_desc: bool = False,
    ) -> Dish:
        with SessionLocal() as db:
            stmt = select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
            if veg_type is not None:
                stmt = stmt.where(Dish.veg_type == veg_type)
            if jain_friendly is not None:
                stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))
            if require_open:
                stmt = stmt.where(Restaurant.is_open.is_(True))
            else:
                stmt = stmt.where(Restaurant.is_open.is_(False))
            if restaurant_id is not None:
                stmt = stmt.where(Dish.restaurant_id == restaurant_id)
            if max_price is not None:
                stmt = stmt.where(Dish.price <= max_price)
            if allergen is not None:
                stmt = stmt.where(Dish.allergens.op("?|")(cast([allergen], ARRAY(String))))
            if order_by_price_desc:
                stmt = stmt.order_by(Dish.price.desc())
            dish = db.scalars(stmt.limit(1)).first()
        assert dish is not None, "no dataset dish matched the requested criteria"
        return dish

    return _pick
