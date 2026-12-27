"""Seed the database from the original dataset.

Reads ``dataset/restaurants.json`` and ``dataset/dishes.json`` (read-only) and
upserts them by their original ids (``R001``…, ``D0001``…). Idempotent: safe to
run repeatedly.

The dataset files are never modified.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT
from app.models import Dish, Restaurant

DATASET_DIR = PROJECT_ROOT / "dataset"


def _load_json(name: str) -> list[dict[str, Any]]:
    with (DATASET_DIR / name).open(encoding="utf-8") as fh:
        return json.load(fh)


def load_restaurants() -> list[dict[str, Any]]:
    """Return restaurant rows shaped for the ``restaurants`` table."""
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "city": row["city"],
            "cuisine": row["cuisine"],
            "description": row["description"],
            "lat": float(row["lat"]),
            "lng": float(row["lng"]),
            "rating": float(row["rating"]),
            "open_hours": row["open_hours"],
            "is_open": bool(row["is_open"]),
            "price_band": int(row["price_band"]),
        }
        for row in _load_json("restaurants.json")
    ]


def load_dishes() -> list[dict[str, Any]]:
    """Return dish rows shaped for the ``dishes`` table."""
    return [
        {
            "id": row["id"],
            "restaurant_id": row["restaurant_id"],
            "name": row["name"],
            "veg_type": row["veg_type"],
            "jain_friendly": bool(row["jain_friendly"]),
            "spice_level": int(row["spice_level"]),
            "allergens": list(row["allergens"]),
            "price": int(row["price"]),
            "prep_minutes": int(row["prep_minutes"]),
            "rating": float(row["rating"]),
        }
        for row in _load_json("dishes.json")
    ]


def _upsert(db: Session, model: Any, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    statement = pg_insert(model).values(rows)
    update_columns = {
        col.name: statement.excluded[col.name]
        for col in model.__table__.columns
        if col.name != "id"
    }
    statement = statement.on_conflict_do_update(
        index_elements=["id"], set_=update_columns
    )
    db.execute(statement)


def seed_all(db: Session) -> dict[str, int]:
    """Upsert restaurants then dishes. Returns inserted/updated counts."""
    restaurants = load_restaurants()
    dishes = load_dishes()

    _upsert(db, Restaurant, restaurants)
    db.flush()
    _upsert(db, Dish, dishes)
    db.commit()

    return {
        "restaurants_upserted": len(restaurants),
        "dishes_upserted": len(dishes),
    }


def table_counts(db: Session) -> dict[str, int]:
    """Return live row counts for the seeded tables."""
    return {
        "restaurants": db.scalar(select(func.count()).select_from(Restaurant)) or 0,
        "dishes": db.scalar(select(func.count()).select_from(Dish)) or 0,
    }


def main() -> None:
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        result = seed_all(db)
        counts = table_counts(db)
    print(f"Upserted: {result}")
    print(f"Table counts: {counts}")


if __name__ == "__main__":
    main()
