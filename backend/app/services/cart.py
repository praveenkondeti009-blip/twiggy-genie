"""Cart services: add / view / update / remove / clear with server-side rules.

Prices are always read from the database; nothing client-supplied is trusted.
A cart is bound to a single restaurant and to the authenticated user.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.guardrails import (
    GuardrailViolation,
    check_dish_against_profile,
    check_restaurant_availability,
    compute_totals,
)
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.services.eta import eta_for_cart, is_same_city


def get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def _clear_if_empty(db: Session, cart: Cart) -> None:
    """Reset the bound restaurant when the cart no longer holds any items."""
    if not cart.items:
        cart.restaurant_id = None
        db.add(cart)
        db.commit()


def _get_dish_or_404(db: Session, dish_id: str) -> Dish:
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise GuardrailViolation(
            "dish_not_found", f"Dish {dish_id} was not found.", status_code=404
        )
    return dish


def _validate_dish(db: Session, user: User, dish: Dish) -> Restaurant:
    """Run availability + diet/allergen guardrails for adding ``dish``."""
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise GuardrailViolation(
            "restaurant_not_found",
            f"Restaurant for dish {dish.id} was not found.",
            status_code=404,
        )
    check_restaurant_availability(restaurant)
    check_dish_against_profile(dish, user)
    return restaurant


def add_item(db: Session, user: User, dish_id: str, quantity: int) -> Cart:
    """Add a dish (or increase its quantity). Validates every guardrail."""
    if quantity < 1 or quantity > settings.max_item_quantity:
        raise GuardrailViolation(
            "invalid_quantity",
            f"Quantity must be between 1 and {settings.max_item_quantity}.",
            status_code=422,
        )

    dish = _get_dish_or_404(db, dish_id)
    restaurant = _validate_dish(db, user, dish)

    cart = get_or_create_cart(db, user)

    if cart.restaurant_id and cart.restaurant_id != dish.restaurant_id:
        raise GuardrailViolation(
            "cart_restaurant_mismatch",
            (
                "Your cart already contains items from another restaurant "
                f"({cart.restaurant_id}). Clear the cart first."
            ),
            status_code=409,
        )

    existing = next((i for i in cart.items if i.dish_id == dish_id), None)
    if existing is not None:
        new_qty = existing.quantity + quantity
        if new_qty > settings.max_item_quantity:
            raise GuardrailViolation(
                "invalid_quantity",
                f"Quantity must not exceed {settings.max_item_quantity}.",
                status_code=422,
            )
        existing.quantity = new_qty
        existing.unit_price = dish.price
    else:
        if len(cart.items) >= settings.max_cart_distinct_items:
            raise GuardrailViolation(
                "cart_full",
                f"A cart can hold at most {settings.max_cart_distinct_items} distinct dishes.",
                status_code=409,
            )
        cart.items.append(
            CartItem(dish_id=dish.id, quantity=quantity, unit_price=dish.price)
        )
        cart.restaurant_id = restaurant.id

    db.add(cart)
    db.commit()
    db.refresh(cart)
    return cart


def update_item(
    db: Session,
    user: User,
    dish_id: str,
    *,
    quantity: int | None = None,
    new_dish_id: str | None = None,
) -> Cart:
    """Update an item's quantity and/or replace it with another dish."""
    cart = get_or_create_cart(db, user)
    item = next((i for i in cart.items if i.dish_id == dish_id), None)
    if item is None:
        raise GuardrailViolation(
            "item_not_found", f"Dish {dish_id} is not in your cart.", status_code=404
        )

    if new_dish_id is not None and new_dish_id != dish_id:
        new_dish = _get_dish_or_404(db, new_dish_id)
        restaurant = _validate_dish(db, user, new_dish)
        if cart.restaurant_id and cart.restaurant_id != new_dish.restaurant_id:
            raise GuardrailViolation(
                "cart_restaurant_mismatch",
                "The replacement dish belongs to a different restaurant.",
                status_code=409,
            )
        if any(i.dish_id == new_dish_id for i in cart.items):
            raise GuardrailViolation(
                "duplicate_dish",
                f"Dish {new_dish_id} is already in your cart.",
                status_code=409,
            )
        item.dish_id = new_dish.id
        item.unit_price = new_dish.price
        cart.restaurant_id = restaurant.id

    if quantity is not None:
        if quantity < 1 or quantity > settings.max_item_quantity:
            raise GuardrailViolation(
                "invalid_quantity",
                f"Quantity must be between 1 and {settings.max_item_quantity}.",
                status_code=422,
            )
        item.quantity = quantity

    db.add(cart)
    db.commit()
    db.refresh(cart)
    return cart


def remove_item(db: Session, user: User, dish_id: str) -> Cart:
    cart = get_or_create_cart(db, user)
    item = next((i for i in cart.items if i.dish_id == dish_id), None)
    if item is None:
        raise GuardrailViolation(
            "item_not_found", f"Dish {dish_id} is not in your cart.", status_code=404
        )
    cart.items.remove(item)
    db.delete(item)
    db.commit()
    db.refresh(cart)
    _clear_if_empty(db, cart)
    return cart


def clear_cart(db: Session, user: User) -> Cart:
    cart = get_or_create_cart(db, user)
    for item in list(cart.items):
        db.delete(item)
    cart.items.clear()
    cart.restaurant_id = None
    db.add(cart)
    db.commit()
    db.refresh(cart)
    return cart


def cart_fingerprint(cart: Cart) -> str:
    """A stable hash of the cart's exact contents (ids + quantities + prices)."""
    parts = sorted(
        f"{i.dish_id}:{i.quantity}:{i.unit_price}" for i in cart.items
    )
    raw = f"{cart.restaurant_id}|" + ";".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def cart_summary(db: Session, user: User, cart: Cart) -> dict:
    """Build a full, server-side summary for the cart."""
    lines: list[dict] = []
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
        lines.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": item.quantity,
                "unit_price": unit_price,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": list(dish.allergens or []),
            }
        )

    totals = compute_totals(subtotal)

    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    eta_minutes = None
    if restaurant is not None and lines:
        dest_city = user.city if is_same_city(user.city, restaurant.city) else None
        eta_minutes = eta_for_cart(
            prep_minutes, restaurant.lat, restaurant.lng, None, None, dest_city
        )

    return {
        "cart_id": cart.id,
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
        "items": lines,
        "item_count": sum(i["quantity"] for i in lines),
        "eta_minutes": eta_minutes,
        **totals,
    }
