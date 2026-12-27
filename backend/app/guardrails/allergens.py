"""Allergen guardrail.

Normalises allergen names (with common aliases) and compares a dish's allergen
list against the authenticated user's allergen profile. Any match is rejected.

Missing/unknown allergen data for a dish is handled conservatively: when the
user has at least one allergen on file and the dish's allergen information is
absent (``None``), the dish is treated as *unsafe* and rejected.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.guardrails.errors import GuardrailViolation

# Canonical allergen vocabulary (matches the dataset keys) plus supported aliases.
_ALIASES: dict[str, str] = {
    # tree nuts
    "tree_nut": "tree_nut", "tree_nuts": "tree_nut", "treenut": "tree_nut",
    "treenuts": "tree_nut", "nuts": "tree_nut", "nut": "tree_nut",
    "walnut": "tree_nut", "almond": "tree_nut", "almonds": "tree_nut",
    "cashew": "tree_nut", "cashews": "tree_nut", "pistachio": "tree_nut",
    "hazelnut": "tree_nut",
    # peanut
    "peanut": "peanut", "peanuts": "peanut", "groundnut": "peanut",
    "groundnuts": "peanut",
    # dairy
    "dairy": "dairy", "milk": "dairy", "lactose": "dairy", "cheese": "dairy",
    "paneer": "dairy", "ghee": "dairy", "butter": "dairy", "curd": "dairy",
    "yogurt": "dairy", "cream": "dairy",
    # gluten
    "gluten": "gluten", "wheat": "gluten", "maida": "gluten", "atta": "gluten",
    "flour": "gluten", "bread": "gluten", "barley": "gluten", "rye": "gluten",
    # soy
    "soy": "soy", "soya": "soy", "soybean": "soy", "soybeans": "soy",
    "tofu": "soy",
    # egg
    "egg": "egg", "eggs": "egg",
    # shellfish
    "shellfish": "shellfish", "shell_fish": "shellfish", "shrimp": "shellfish",
    "prawn": "shellfish", "prawns": "shellfish", "crab": "shellfish",
    "lobster": "shellfish",
    # fish
    "fish": "fish",
    # others
    "sesame": "sesame", "tahini": "sesame", "til": "sesame",
    "mustard": "mustard", "sulphite": "sulphite", "sulfite": "sulphite",
}


def normalize_allergen(name: str) -> str:
    """Return the canonical form of ``name`` (lower-cased, alias-resolved)."""
    key = name.strip().lower().replace("-", "_").replace(" ", "_")
    return _ALIASES.get(key, key)


def normalize_allergens(names: Iterable[str]) -> set[str]:
    """Normalise an iterable of allergen names into a canonical set."""
    return {normalize_allergen(n) for n in names if n}


def check_allergens(
    dish_allergens: list[str] | None,
    user_allergens: Iterable[str],
    *,
    dish_name: str = "this dish",
) -> None:
    """Raise :class:`GuardrailViolation` if ``dish_allergens`` hits the user's list."""
    user_set = normalize_allergens(user_allergens)
    if not user_set:
        return

    if dish_allergens is None:
        # Unknown allergen data -> fail safe.
        raise GuardrailViolation(
            "allergen",
            f"Allergen information for {dish_name} is unavailable; blocked for your safety.",
            status_code=409,
        )

    dish_set = normalize_allergens(dish_allergens)
    overlap = dish_set & user_set
    if overlap:
        listed = ", ".join(sorted(overlap))
        raise GuardrailViolation(
            "allergen",
            f"{dish_name} contains allergens you have flagged: {listed}.",
            status_code=409,
        )
