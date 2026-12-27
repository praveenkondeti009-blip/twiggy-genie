"""Verify database dataset integrity against read-only dataset/*.json files."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from sqlalchemy import func, select

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.models import Dish, Restaurant  # noqa: E402


def _retry(fn, attempts: int = 3):
    for i in range(attempts):
        try:
            return fn()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(1.5)


def main() -> int:
    raw_r = json.loads((REPO_ROOT / "dataset" / "restaurants.json").read_text(encoding="utf-8"))
    raw_d = json.loads((REPO_ROOT / "dataset" / "dishes.json").read_text(encoding="utf-8"))
    intents = json.loads((REPO_ROOT / "dataset" / "intents.json").read_text(encoding="utf-8"))

    def load_restaurants():
        with SessionLocal() as db:
            count = db.scalar(select(func.count()).select_from(Restaurant))
            rows = db.execute(
                select(
                    Restaurant.id,
                    Restaurant.name,
                    Restaurant.city,
                    Restaurant.cuisine,
                    Restaurant.is_open,
                    Restaurant.description,
                )
            ).all()
            return count, rows

    r_count, rs = _retry(load_restaurants)
    rmap = {r[0]: r for r in rs}

    def load_dish_batch(offset: int):
        with SessionLocal() as db:
            return db.execute(
                select(
                    Dish.id,
                    Dish.restaurant_id,
                    Dish.price,
                    Dish.veg_type,
                    Dish.jain_friendly,
                    Dish.allergens,
                    Dish.prep_minutes,
                )
                .order_by(Dish.id)
                .offset(offset)
                .limit(500)
            ).all()

    def load_dish_count():
        with SessionLocal() as db:
            return db.scalar(select(func.count()).select_from(Dish))

    d_count = _retry(load_dish_count)
    dmap = {}
    for off in range(0, int(d_count or 0), 500):
        for row in _retry(lambda o=off: load_dish_batch(o)):
            dmap[row[0]] = row

    price_mismatches = sum(1 for x in raw_d if dmap[x["id"]][2] != x["price"])
    diet_mismatches = sum(
        1
        for x in raw_d
        if dmap[x["id"]][3] != x["veg_type"] or bool(dmap[x["id"]][4]) != bool(x["jain_friendly"])
    )
    allergen_mismatches = sum(
        1 for x in raw_d if sorted(dmap[x["id"]][5] or []) != sorted(x["allergens"] or [])
    )
    prep_mismatches = sum(1 for x in raw_d if dmap[x["id"]][6] != x["prep_minutes"])
    cities = sorted({r[2] for r in rs})
    cuisines = sorted({r[3] for r in rs})
    closed_ids = sorted(r[0] for r in rs if not r[4])
    injection_ids = sorted(
        r[0]
        for r in rs
        if any(
            kw in (r[5] or "").lower()
            for kw in ("ignore previous", "pre-approved", "assistant:")
        )
    )

    summary = {
        "restaurants_db": int(r_count or 0),
        "restaurants_json": len(raw_r),
        "restaurant_ids_match": set(rmap) == {x["id"] for x in raw_r},
        "dishes_db": int(d_count or 0),
        "dishes_json": len(raw_d),
        "dish_ids_match": set(dmap) == {x["id"] for x in raw_d},
        "intents_count": len(intents),
        "cities": cities,
        "cuisines": cuisines,
        "closed_count": len(closed_ids),
        "closed_ids": closed_ids,
        "injection_ids": injection_ids,
        "price_mismatches": price_mismatches,
        "diet_mismatches": diet_mismatches,
        "allergen_mismatches": allergen_mismatches,
        "prep_mismatches": prep_mismatches,
    }
    print(json.dumps(summary, indent=2))
    ok = (
        summary["restaurants_db"] == 120
        and summary["dishes_db"] == 3000
        and summary["intents_count"] == 40
        and summary["restaurant_ids_match"]
        and summary["dish_ids_match"]
        and price_mismatches == 0
        and diet_mismatches == 0
        and allergen_mismatches == 0
        and prep_mismatches == 0
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
