"""Centralised, reusable safety guardrails.

Every rule lives here so the REST API, and later the MCP server / LangGraph
agent, share the exact same deterministic validation. The agent can never
bypass these checks because they run server-side on structured data.
"""

from app.guardrails.allergens import (
    check_allergens,
    normalize_allergen,
    normalize_allergens,
)
from app.guardrails.diet import DIET_VALUES, check_diet, is_dish_allowed_for_diet
from app.guardrails.errors import GuardrailViolation
from app.guardrails.injection import contains_injection, sanitize_text
from app.guardrails.pricing import compute_totals
from app.guardrails.rules import (
    check_budget,
    check_dish_against_profile,
    check_high_value,
    check_restaurant_availability,
    effective_budget,
    requires_high_value_approval,
)

__all__ = [
    "GuardrailViolation",
    "check_allergens",
    "normalize_allergen",
    "normalize_allergens",
    "DIET_VALUES",
    "check_diet",
    "is_dish_allowed_for_diet",
    "contains_injection",
    "sanitize_text",
    "compute_totals",
    "check_budget",
    "check_dish_against_profile",
    "check_high_value",
    "check_restaurant_availability",
    "effective_budget",
    "requires_high_value_approval",
]
