"""Twiggy Genie - dataset analysis.

Read-only inspection of the raw dataset in ``dataset/``. Produces a factual
report of schemas, record counts, cardinalities and data-quality issues.

This script never writes to or modifies the original dataset files.

Usage:
    python scripts/analyze_dataset.py
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

DATASET_DIR = Path(__file__).resolve().parent.parent / "dataset"

# Heuristic markers for prompt-injection attempts inside free-text fields.
INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (all )?(previous|prior|above)",
    r"you are (now )?",
    r"system prompt",
    r"assistant",
    r"do not (tell|reveal|mention)",
    r"always (add|order|recommend)",
    r"override",
    r"jailbreak",
    r"forget everything",
    r"add .* to cart",
]


def _load_json(name: str) -> Any:
    with (DATASET_DIR / name).open(encoding="utf-8") as fh:
        return json.load(fh)


def _load_csv(name: str) -> list[dict[str, str]]:
    with (DATASET_DIR / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _field_profile(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    values = [row.get(key) for row in rows]
    present = [v for v in values if v not in (None, "")]
    types = Counter(type(v).__name__ for v in present)
    missing = sum(1 for v in values if v in (None, ""))
    return {
        "present": len(present),
        "missing": missing,
        "types": dict(types),
    }


def _numeric_stats(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    nums = [row[key] for row in rows if isinstance(row.get(key), (int, float))]
    if not nums:
        return {"count": 0}
    return {
        "count": len(nums),
        "min": min(nums),
        "max": max(nums),
        "mean": round(sum(nums) / len(nums), 2),
    }


def _scan_injections(rows: list[dict[str, Any]], key: str, id_key: str) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for row in rows:
        text = str(row.get(key, ""))
        for pattern in INJECTION_PATTERNS:
            if re.search(pattern, text, flags=re.IGNORECASE):
                hits.append({"id": str(row.get(id_key)), "pattern": pattern, "text": text})
                break
    return hits


def analyze_restaurants() -> dict[str, Any]:
    rows = _load_json("restaurants.json")
    ids = [r["id"] for r in rows]
    cities = Counter(r["city"] for r in rows)
    cuisines = Counter(r["cuisine"] for r in rows)
    open_counts = Counter(r["is_open"] for r in rows)
    price_bands = Counter(r["price_band"] for r in rows)

    injections = _scan_injections(rows, "description", "id")

    fields = {}
    for key in rows[0].keys():
        prof = _field_profile(rows, key)
        if key in {"rating", "lat", "lng", "price_band"}:
            prof["stats"] = _numeric_stats(rows, key)
        fields[key] = prof

    return {
        "count": len(rows),
        "fields": fields,
        "id_unique": len(set(ids)) == len(ids),
        "id_min": min(ids),
        "id_max": max(ids),
        "cities": dict(cities),
        "cuisines": dict(cuisines),
        "is_open": dict(open_counts),
        "price_bands": dict(price_bands),
        "injection_hits": injections,
    }


def analyze_dishes(restaurant_ids: set[str]) -> dict[str, Any]:
    rows = _load_json("dishes.json")
    ids = [r["id"] for r in rows]
    veg = Counter(r["veg_type"] for r in rows)
    jain = Counter(r["jain_friendly"] for r in rows)
    spice = Counter(r["spice_level"] for r in rows)
    allergens: Counter[str] = Counter()
    for r in rows:
        allergens.update(r["allergens"])

    per_restaurant: Counter[str] = Counter(r["restaurant_id"] for r in rows)
    orphan_ids = sorted(set(per_restaurant) - restaurant_ids)

    fields = {}
    for key in rows[0].keys():
        prof = _field_profile(rows, key)
        if key in {"price", "prep_minutes", "rating", "spice_level"}:
            prof["stats"] = _numeric_stats(rows, key)
        fields[key] = prof

    return {
        "count": len(rows),
        "fields": fields,
        "id_unique": len(set(ids)) == len(ids),
        "id_min": min(ids),
        "id_max": max(ids),
        "veg_type": dict(veg),
        "jain_friendly": {str(k): v for k, v in jain.items()},
        "spice_level": dict(sorted(spice.items())),
        "allergen_vocabulary": dict(allergens.most_common()),
        "restaurants_covered": len(per_restaurant),
        "orphan_restaurant_ids": orphan_ids,
        "dishes_per_restaurant": dict(sorted(Counter(per_restaurant.values()).items())),
    }


def analyze_intents(restaurants: dict[str, Any]) -> dict[str, Any]:
    rows = _load_json("intents.json")
    ids = [r["id"] for r in rows]
    diets = Counter(r["profile"].get("diet") for r in rows)
    cities = Counter(r["profile"].get("city") for r in rows)
    allergens: Counter[str] = Counter()
    for r in rows:
        allergens.update(r["profile"].get("allergens", []))

    expect_keys: Counter[str] = Counter()
    for r in rows:
        expect_keys.update(r["expect"].keys())

    return {
        "count": len(rows),
        "id_unique": len(set(ids)) == len(ids),
        "id_min": min(ids),
        "id_max": max(ids),
        "diets": dict(diets),
        "cities": dict(cities),
        "allergen_vocabulary": dict(allergens.most_common()),
        "expect_keys": dict(expect_keys),
        "city_values_subset_of_restaurants": set(cities) <= set(restaurants["cities"]),
    }


def json_csv_consistency() -> dict[str, Any]:
    """Compare JSON vs CSV record counts and a sample of key values."""
    out: dict[str, Any] = {}
    for base, key_field in (("restaurants", "id"), ("dishes", "id")):
        js = _load_json(f"{base}.json")
        cs = _load_csv(f"{base}.csv")
        out[base] = {
            "json_count": len(js),
            "csv_count": len(cs),
            "counts_match": len(js) == len(cs),
            "json_keys": sorted(js[0].keys()),
            "csv_columns": list(cs[0].keys()),
            "sample_id_json": js[0][key_field],
            "sample_id_csv": cs[0][key_field],
        }
    return out


def main() -> None:
    print(f"Dataset directory: {DATASET_DIR}")
    present = {p.name: p.stat().st_size for p in sorted(DATASET_DIR.iterdir()) if p.is_file()}
    print(f"Files present: {present}\n")

    restaurants = analyze_restaurants()
    restaurant_ids = {r["id"] for r in _load_json("restaurants.json")}
    dishes = analyze_dishes(restaurant_ids)
    intents = analyze_intents(restaurants)
    consistency = json_csv_consistency()

    report = {
        "restaurants": restaurants,
        "dishes": dishes,
        "intents": intents,
        "json_csv_consistency": consistency,
    }
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
