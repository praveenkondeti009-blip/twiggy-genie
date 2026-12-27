"""Database connectivity, seeding and integrity tests (require PostgreSQL)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.seed import table_counts
from app.db.session import SessionLocal
from app.models import Dish, Restaurant


def test_health_reports_connected_database(client: TestClient, db_available: bool) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"]["connected"] is True


def test_seed_counts(db_available: bool) -> None:
    with SessionLocal() as db:
        counts = table_counts(db)
    assert counts["restaurants"] == 120, counts
    assert counts["dishes"] == 3000, counts


def test_ids_preserved(db_available: bool) -> None:
    with SessionLocal() as db:
        assert db.get(Restaurant, "R001") is not None
        assert db.get(Dish, "D0001") is not None
        first = db.get(Restaurant, "R001")
        assert first.name == "Chaat Hub 1"
        assert first.city == "Bengaluru"


def test_no_orphan_dishes(db_available: bool) -> None:
    with SessionLocal() as db:
        orphans = db.scalar(
            select(func.count())
            .select_from(Dish)
            .outerjoin(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.id.is_(None))
        )
    assert orphans == 0


def test_dishes_per_restaurant(db_available: bool) -> None:
    with SessionLocal() as db:
        grouped = db.execute(
            select(Dish.restaurant_id, func.count()).group_by(Dish.restaurant_id)
        ).all()
    assert len(grouped) == 120
    assert all(count == 25 for _rid, count in grouped)
