"""Cart endpoints (all require authentication)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.cart import CartItemAdd, CartItemUpdate, CartOut
from app.services import cart as cart_service

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("", response_model=CartOut, summary="View the current cart")
def view_cart(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    cart = cart_service.get_or_create_cart(db, user)
    return cart_service.cart_summary(db, user, cart)


@router.post(
    "/items",
    response_model=CartOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a dish to the cart",
)
def add_item(
    payload: CartItemAdd,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    cart = cart_service.add_item(db, user, payload.dish_id, payload.quantity)
    return cart_service.cart_summary(db, user, cart)


@router.patch(
    "/items/{dish_id}",
    response_model=CartOut,
    summary="Update an item (quantity and/or replace the dish)",
)
def update_item(
    dish_id: str,
    payload: CartItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    cart = cart_service.update_item(
        db, user, dish_id, quantity=payload.quantity, new_dish_id=payload.new_dish_id
    )
    return cart_service.cart_summary(db, user, cart)


@router.delete("/items/{dish_id}", response_model=CartOut, summary="Remove an item")
def remove_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    cart = cart_service.remove_item(db, user, dish_id)
    return cart_service.cart_summary(db, user, cart)


@router.delete("", response_model=CartOut, summary="Clear the cart")
def clear_cart(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    cart = cart_service.clear_cart(db, user)
    return cart_service.cart_summary(db, user, cart)
