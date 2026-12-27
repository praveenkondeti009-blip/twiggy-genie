"""Per-user preference memory.

Remembered preferences are *derived* from the user's own past orders (frequent
cuisines, previously ordered restaurants and typical spend). They are strictly
advisory: they can never widen the user's diet / allergen / budget constraints,
which remain enforced by the deterministic guardrails. A user can reset memory,
which excludes orders placed before the reset instant.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Order, OrderItem, Restaurant, User

_TOP_N = 3


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _recent_orders(db: Session, user: User) -> list[Order]:
    stmt = select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(50)
    orders = list(db.scalars(stmt).unique())
    reset = _as_utc(user.memory_reset_at)
    if reset is not None:
        orders = [o for o in orders if (_as_utc(o.placed_at) or reset) > reset]
    return orders


def derive_preferences(db: Session, user: User) -> dict:
    """Return a structured summary of remembered preferences."""
    orders = _recent_orders(db, user)
    if not orders:
        return {
            "orders_considered": 0,
            "top_cuisines": [],
            "top_restaurants": [],
            "average_spend": None,
        }

    restaurant_counts: Counter[str] = Counter()
    cuisine_counts: Counter[str] = Counter()
    spend: list[int] = []

    for order in orders:
        spend.append(order.total_amount)
        restaurant_counts[order.restaurant_name or order.restaurant_id] += 1
        restaurant = db.get(Restaurant, order.restaurant_id)
        if restaurant is not None:
            cuisine_counts[restaurant.cuisine] += 1

    return {
        "orders_considered": len(orders),
        "top_cuisines": [name for name, _ in cuisine_counts.most_common(_TOP_N)],
        "top_restaurants": [name for name, _ in restaurant_counts.most_common(_TOP_N)],
        "average_spend": round(sum(spend) / len(spend)) if spend else None,
    }


def build_preference_context(db: Session, user: User) -> str | None:
    """Render remembered preferences as an advisory prompt block (or ``None``)."""
    summary = derive_preferences(db, user)
    if not summary["orders_considered"]:
        return None
    lines = [f"- Past orders considered: {summary['orders_considered']}"]
    if summary["top_cuisines"]:
        lines.append(f"- Cuisines they order most: {', '.join(summary['top_cuisines'])}")
    if summary["top_restaurants"]:
        lines.append(f"- Restaurants they order from often: {', '.join(summary['top_restaurants'])}")
    if summary["average_spend"] is not None:
        lines.append(f"- Typical order spend: about Rs {summary['average_spend']}")
    lines.append(
        "- These are suggestions only. Always obey the user's current request and their "
        "diet, allergen and budget rules."
    )
    return "\n".join(lines)


def reset_memory(user: User, when) -> None:
    """Exclude all orders placed so far from future preference derivation."""
    user.memory_reset_at = when


def frequent_dish_ids(db: Session, user: User, limit: int = 5) -> list[str]:
    """Return the dish ids the user orders most often (for recommendations)."""
    orders = _recent_orders(db, user)
    order_ids = [o.id for o in orders]
    if not order_ids:
        return []
    rows = db.scalars(
        select(OrderItem.dish_id).where(OrderItem.order_id.in_(order_ids))
    ).all()
    counts = Counter(rows)
    return [dish_id for dish_id, _ in counts.most_common(limit)]


__all__ = [
    "derive_preferences",
    "build_preference_context",
    "reset_memory",
    "frequent_dish_ids",
]
