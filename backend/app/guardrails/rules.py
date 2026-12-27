"""Availability, budget and high-value guardrails + profile checks."""

from __future__ import annotations

from app.core.config import settings
from app.guardrails.allergens import check_allergens
from app.guardrails.diet import check_diet
from app.guardrails.errors import GuardrailViolation


def check_restaurant_availability(restaurant: object) -> None:
    """Raise if the restaurant is closed (cannot accept new orders)."""
    if not getattr(restaurant, "is_open", False):
        name = getattr(restaurant, "name", "This restaurant")
        raise GuardrailViolation(
            "restaurant_closed",
            f"{name} is currently closed and cannot accept orders.",
            status_code=409,
        )


def check_dish_against_profile(dish: object, user: object) -> None:
    """Run diet + allergen checks for ``dish`` against ``user``'s profile."""
    dish_name = getattr(dish, "name", "This dish")
    check_diet(
        getattr(dish, "veg_type"),
        getattr(dish, "jain_friendly", False),
        getattr(user, "diet", None),
        dish_name=dish_name,
    )
    check_allergens(
        getattr(dish, "allergens", None),
        getattr(user, "allergens", None) or [],
        dish_name=dish_name,
    )


def effective_budget(user: object, explicit_budget: int | None) -> int | None:
    """Return the budget to enforce: explicit request value else profile value."""
    if explicit_budget is not None:
        return explicit_budget
    return getattr(user, "budget", None)


def check_budget(user: object, total_amount: int, explicit_budget: int | None = None) -> None:
    """Raise if ``total_amount`` exceeds the effective budget."""
    budget = effective_budget(user, explicit_budget)
    if budget is not None and total_amount > budget:
        raise GuardrailViolation(
            "budget",
            f"Order total ₹{total_amount} exceeds the budget of ₹{budget}.",
            status_code=409,
        )


def requires_high_value_approval(total_amount: int) -> bool:
    """Return whether ``total_amount`` crosses the extra-approval threshold."""
    return total_amount > settings.high_value_order_threshold


def check_high_value(total_amount: int, extra_approved: bool) -> None:
    """Raise when a high-value order lacks the separate explicit approval."""
    if requires_high_value_approval(total_amount) and not extra_approved:
        raise GuardrailViolation(
            "high_value",
            (
                f"Orders above ₹{settings.high_value_order_threshold} need an "
                "additional explicit confirmation."
            ),
            status_code=409,
        )
