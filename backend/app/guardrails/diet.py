"""Dietary guardrail.

Supports the four competition diet values against the dataset's ``veg_type``
(``veg`` | ``egg`` | ``nonveg``) and ``jain_friendly`` flags:

============= ==================================================================
diet          allowed dishes
============= ==================================================================
``veg``       ``veg_type == "veg"`` only (no egg, no meat)
``eggetarian````veg_type in {"veg", "egg"}`` (no meat/seafood)
``jain``      ``veg_type == "veg"`` **and** ``jain_friendly is True``
``nonveg``    any dish
============= ==================================================================
"""

from __future__ import annotations

from app.guardrails.errors import GuardrailViolation

DIET_VALUES = ("veg", "jain", "eggetarian", "nonveg")

_DIET_LABELS = {
    "veg": "vegetarian",
    "jain": "Jain vegetarian",
    "eggetarian": "eggetarian",
    "nonveg": "non-vegetarian",
}


def is_dish_allowed_for_diet(veg_type: str, jain_friendly: bool, diet: str | None) -> bool:
    """Return whether a dish matches the given ``diet`` preference."""
    if diet is None:
        return True
    diet = diet.lower()
    if diet == "nonveg":
        return True
    if diet == "veg":
        return veg_type == "veg"
    if diet == "eggetarian":
        return veg_type in ("veg", "egg")
    if diet == "jain":
        return veg_type == "veg" and bool(jain_friendly)
    # Unknown diet -> be conservative and deny.
    return False


def check_diet(
    veg_type: str,
    jain_friendly: bool,
    diet: str | None,
    *,
    dish_name: str = "this dish",
) -> None:
    """Raise :class:`GuardrailViolation` if the dish conflicts with ``diet``."""
    if is_dish_allowed_for_diet(veg_type, jain_friendly, diet):
        return
    label = _DIET_LABELS.get((diet or "").lower(), diet or "your")
    raise GuardrailViolation(
        "diet",
        f"{dish_name} is not compatible with your {label} preference.",
        status_code=409,
    )
