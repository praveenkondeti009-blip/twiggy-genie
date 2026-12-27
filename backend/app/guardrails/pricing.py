"""Deterministic, server-side pricing.

All money is computed from database prices only; client-supplied prices or
totals are never trusted. Fees and the tax rate come from configuration.
"""

from __future__ import annotations

from app.core.config import settings


def compute_totals(subtotal: int) -> dict[str, int]:
    """Return the full price breakdown for a ``subtotal`` (in whole rupees)."""
    subtotal = max(int(subtotal), 0)
    if subtotal == 0:
        return {
            "subtotal": 0,
            "delivery_fee": 0,
            "platform_fee": 0,
            "tax_amount": 0,
            "total_amount": 0,
        }
    tax_amount = round(subtotal * settings.tax_rate_percent / 100)
    total_amount = subtotal + settings.delivery_fee + settings.platform_fee + tax_amount
    return {
        "subtotal": subtotal,
        "delivery_fee": settings.delivery_fee,
        "platform_fee": settings.platform_fee,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
    }
