"""Order services: preview, confirmation, placement, history, tracking, cancel.

Safety model
------------
* No order can be placed without a valid, single-use, unexpired confirmation
  bound to the authenticated user and the exact cart contents.
* All guardrails are re-validated immediately before placement.
* Placement runs inside a single transaction that locks the confirmation row,
  preventing duplicate orders from concurrent requests.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.guardrails import (
    GuardrailViolation,
    check_budget,
    check_dish_against_profile,
    check_high_value,
    check_restaurant_availability,
    compute_totals,
    requires_high_value_approval,
)
from app.models import (
    ORDER_TRANSITIONS,
    Cart,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
)
from app.services import cart as cart_service
from app.services.eta import eta_for_cart, is_same_city

# Statuses from which an order may still be cancelled.
CANCELLABLE_STATUSES = ("placed", "accepted")

_STATUS_TIMESTAMP_COLUMN = {
    "accepted": "accepted_at",
    "preparing": "preparing_at",
    "out_for_delivery": "out_for_delivery_at",
    "delivered": "delivered_at",
    "cancelled": "cancelled_at",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    """Return ``value`` as an aware UTC datetime (DB may return naive)."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def set_order_status(order: Order, new_status: str, when: datetime | None = None) -> None:
    """Transition ``order`` to ``new_status``, enforcing the lifecycle rules."""
    allowed = ORDER_TRANSITIONS.get(order.status, ())
    if new_status not in allowed:
        raise GuardrailViolation(
            "invalid_transition",
            f"Cannot move an order from '{order.status}' to '{new_status}'.",
            status_code=409,
        )
    when = when or _now()
    order.status = new_status
    column = _STATUS_TIMESTAMP_COLUMN.get(new_status)
    if column:
        setattr(order, column, when)


def _cart_lines(db: Session, cart: Cart) -> tuple[list[dict], list[Dish], int, list[int]]:
    """Return (lines, dishes, subtotal, prep_minutes) from server-side prices."""
    lines: list[dict] = []
    dishes: list[Dish] = []
    subtotal = 0
    prep_minutes: list[int] = []
    for item in sorted(cart.items, key=lambda i: i.dish_id):
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            continue
        unit_price = dish.price
        line_total = unit_price * item.quantity
        subtotal += line_total
        prep_minutes.append(dish.prep_minutes)
        dishes.append(dish)
        lines.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": item.quantity,
                "unit_price": unit_price,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": list(dish.allergens or []),
            }
        )
    return lines, dishes, subtotal, prep_minutes


def build_preview(
    db: Session,
    user: User,
    *,
    explicit_budget: int | None = None,
    delivery_address: str | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> dict:
    """Compute a server-authoritative order preview with validation results."""
    cart = cart_service.get_or_create_cart(db, user)
    if not cart.items:
        raise GuardrailViolation("empty_cart", "Your cart is empty.", status_code=409)
    if not cart.restaurant_id:
        raise GuardrailViolation("empty_cart", "Your cart is empty.", status_code=409)

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise GuardrailViolation(
            "restaurant_not_found", "The cart's restaurant no longer exists.", status_code=404
        )

    lines, dishes, subtotal, prep_minutes = _cart_lines(db, cart)
    totals = compute_totals(subtotal)
    dest_city = user.city if is_same_city(user.city, restaurant.city) else None
    eta_minutes = eta_for_cart(
        prep_minutes, restaurant.lat, restaurant.lng, user_lat, user_lng, dest_city
    ) or 30

    validations: list[dict] = []

    def run(rule: str, check) -> None:
        try:
            check()
            validations.append({"rule": rule, "ok": True, "message": "ok"})
        except GuardrailViolation as exc:
            validations.append({"rule": rule, "ok": False, "message": exc.message})

    run("restaurant_availability", lambda: check_restaurant_availability(restaurant))
    for dish in dishes:
        run(
            f"diet_allergen:{dish.id}",
            lambda d=dish: check_dish_against_profile(d, user),
        )
    run("budget", lambda: check_budget(user, totals["total_amount"], explicit_budget))

    can_place = all(v["ok"] for v in validations)

    return {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "restaurant_city": restaurant.city,
        "items": lines,
        "item_count": sum(line["quantity"] for line in lines),
        "eta_minutes": eta_minutes,
        "delivery_address": delivery_address,
        "validations": validations,
        "can_place": can_place,
        "requires_extra_approval": requires_high_value_approval(totals["total_amount"]),
        "_explicit_budget": explicit_budget,
        **totals,
    }


def create_confirmation(db: Session, user: User, cart: Cart, preview: dict) -> OrderConfirmation:
    """Persist a single-use confirmation bound to the user + cart contents."""
    confirmation = OrderConfirmation(
        id=str(uuid.uuid4()),
        user_id=user.id,
        restaurant_id=preview["restaurant_id"],
        cart_fingerprint=cart_service.cart_fingerprint(cart),
        subtotal=preview["subtotal"],
        total_amount=preview["total_amount"],
        eta_minutes=preview["eta_minutes"],
        requires_extra_approval=preview["requires_extra_approval"],
        extra_approved=False,
        payload={
            "items": preview["items"],
            "restaurant_id": preview["restaurant_id"],
            "restaurant_name": preview["restaurant_name"],
            "eta_minutes": preview["eta_minutes"],
            "explicit_budget": preview["_explicit_budget"],
            "delivery_address": preview["delivery_address"],
        },
        expires_at=_now() + timedelta(seconds=settings.confirmation_ttl_seconds),
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)
    return confirmation


def preview_order(db: Session, user: User, **kwargs) -> dict:
    """Preview the cart and, when it can be placed, mint a confirmation token."""
    preview = build_preview(db, user, **kwargs)
    if preview["can_place"]:
        cart = cart_service.get_or_create_cart(db, user)
        confirmation = create_confirmation(db, user, cart, preview)
        preview["confirmation_id"] = confirmation.id
        preview["expires_at"] = confirmation.expires_at
    else:
        preview["confirmation_id"] = None
        preview["expires_at"] = None
    preview.pop("_explicit_budget", None)
    return preview


def _locked_confirmation(db: Session, user: User, confirmation_id: str) -> OrderConfirmation:
    confirmation = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id)
        .with_for_update()
    )
    if confirmation is None or confirmation.user_id != user.id:
        db.rollback()
        raise GuardrailViolation(
            "confirmation_not_found", "Confirmation not found.", status_code=404
        )
    return confirmation


def approve_high_value(db: Session, user: User, confirmation_id: str) -> OrderConfirmation:
    """Record the separate, explicit approval for a high-value order preview."""
    confirmation = _locked_confirmation(db, user, confirmation_id)
    if confirmation.used_at is not None:
        db.rollback()
        raise GuardrailViolation(
            "confirmation_used", "This confirmation has already been used.", status_code=409
        )
    if _as_utc(confirmation.expires_at) < _now():
        db.rollback()
        raise GuardrailViolation(
            "confirmation_expired", "This confirmation has expired.", status_code=410
        )
    confirmation.extra_approved = True
    db.commit()
    db.refresh(confirmation)
    return confirmation


def place_order(db: Session, user: User, confirmation_id: str) -> Order:
    """Place an order for a valid confirmation, revalidating everything."""
    confirmation = _locked_confirmation(db, user, confirmation_id)

    if confirmation.used_at is not None:
        db.rollback()
        raise GuardrailViolation(
            "confirmation_used", "This confirmation has already been used.", status_code=409
        )
    if _as_utc(confirmation.expires_at) < _now():
        db.rollback()
        raise GuardrailViolation(
            "confirmation_expired", "This confirmation has expired.", status_code=410
        )

    # The cart must be unchanged since the preview.
    cart = cart_service.get_or_create_cart(db, user)
    if not cart.items or cart_service.cart_fingerprint(cart) != confirmation.cart_fingerprint:
        db.rollback()
        raise GuardrailViolation(
            "confirmation_invalidated",
            "Your cart changed after the preview; please preview again.",
            status_code=409,
        )

    payload = confirmation.payload or {}
    restaurant = db.get(Restaurant, confirmation.restaurant_id)
    if restaurant is None:
        db.rollback()
        raise GuardrailViolation(
            "restaurant_not_found", "The restaurant no longer exists.", status_code=404
        )

    # Re-validate every guardrail against current data.
    check_restaurant_availability(restaurant)
    dishes = [db.get(Dish, line["dish_id"]) for line in payload.get("items", [])]
    for dish in dishes:
        if dish is not None:
            check_dish_against_profile(dish, user)
    check_budget(user, confirmation.total_amount, payload.get("explicit_budget"))
    check_high_value(confirmation.total_amount, confirmation.extra_approved)

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        status="placed",
        subtotal=confirmation.subtotal,
        delivery_fee=compute_totals(confirmation.subtotal)["delivery_fee"],
        platform_fee=compute_totals(confirmation.subtotal)["platform_fee"],
        tax_amount=compute_totals(confirmation.subtotal)["tax_amount"],
        total_amount=confirmation.total_amount,
        eta_minutes=confirmation.eta_minutes,
        delivery_address=payload.get("delivery_address"),
    )
    for line in payload.get("items", []):
        order.items.append(
            OrderItem(
                dish_id=line["dish_id"],
                dish_name=line["dish_name"],
                quantity=line["quantity"],
                unit_price=line["unit_price"],
            )
        )

    confirmation.used_at = _now()
    db.add(order)
    db.flush()

    # Empty the cart on successful placement (also invalidates other tokens).
    for item in list(cart.items):
        db.delete(item)
    cart.items.clear()
    cart.restaurant_id = None
    db.add(cart)

    db.commit()
    db.refresh(order)
    return order


def list_orders(db: Session, user: User, *, page: int = 1, page_size: int = 20) -> tuple[list[Order], int]:
    stmt = select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())
    orders = list(db.scalars(stmt).unique())
    start = max(page - 1, 0) * page_size
    return orders[start : start + page_size], len(orders)


def get_order(db: Session, user: User, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise GuardrailViolation("order_not_found", "Order not found.", status_code=404)
    return order


def cancel_order(db: Session, user: User, order_id: int) -> Order:
    """Cancel an order while it is still eligible (placed or accepted)."""
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise GuardrailViolation("order_not_found", "Order not found.", status_code=404)
    if order.status not in CANCELLABLE_STATUSES:
        raise GuardrailViolation(
            "not_cancellable",
            f"An order in '{order.status}' can no longer be cancelled.",
            status_code=409,
        )
    set_order_status(order, "cancelled")
    db.add(order)
    db.commit()
    db.refresh(order)
    return order
