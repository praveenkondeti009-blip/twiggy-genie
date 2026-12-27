"""Order endpoints: preview, approval, placement, history, tracking, cancel.

There is deliberately **no** endpoint that places an order without a valid
confirmation token.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import ORDER_TRANSITIONS, Order, User
from app.schemas.common import Page
from app.schemas.order import (
    ApprovalOut,
    ConfirmationRequest,
    OrderOut,
    OrderPreviewOut,
    OrderPreviewRequest,
    OrderTrackingOut,
    PlaceOrderRequest,
)
from app.services import orders as orders_service

router = APIRouter(prefix="/orders", tags=["orders"])


def _order_dict(order: Order, *, tracking: bool = False) -> dict:
    items = [
        {
            "dish_id": i.dish_id,
            "dish_name": i.dish_name,
            "quantity": i.quantity,
            "unit_price": i.unit_price,
            "line_total": i.unit_price * i.quantity,
        }
        for i in order.items
    ]
    data = {
        "id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "platform_fee": order.platform_fee,
        "tax_amount": order.tax_amount,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "delivery_address": order.delivery_address,
        "placed_at": order.placed_at,
        "accepted_at": order.accepted_at,
        "preparing_at": order.preparing_at,
        "out_for_delivery_at": order.out_for_delivery_at,
        "delivered_at": order.delivered_at,
        "cancelled_at": order.cancelled_at,
        "items": items,
        "cancellable": order.status in orders_service.CANCELLABLE_STATUSES,
    }
    if tracking:
        forward = [s for s in ORDER_TRANSITIONS.get(order.status, ()) if s != "cancelled"]
        data["next_status"] = forward[0] if forward else None
    return data


@router.post("/preview", response_model=OrderPreviewOut, summary="Preview the cart")
def preview_order(
    payload: OrderPreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return orders_service.preview_order(
        db,
        user,
        explicit_budget=payload.budget,
        delivery_address=payload.delivery_address,
        user_lat=payload.lat,
        user_lng=payload.lng,
    )


@router.post(
    "/approve-high-value",
    response_model=ApprovalOut,
    summary="Explicitly approve a high-value order preview",
)
def approve_high_value(
    payload: ConfirmationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    confirmation = orders_service.approve_high_value(db, user, payload.confirmation_id)
    return {
        "confirmation_id": confirmation.id,
        "extra_approved": confirmation.extra_approved,
        "expires_at": confirmation.expires_at,
    }


@router.post(
    "/place",
    response_model=OrderOut,
    status_code=status.HTTP_201_CREATED,
    summary="Place an order using a confirmation token",
)
def place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    order = orders_service.place_order(db, user, payload.confirmation_id)
    return _order_dict(order)


@router.get("", response_model=Page[OrderOut], summary="List the user's orders")
def list_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    orders, total = orders_service.list_orders(db, user, page=page, page_size=page_size)
    return {
        "items": [_order_dict(o) for o in orders],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
    }


@router.get("/{order_id}", response_model=OrderTrackingOut, summary="Track an order")
def track_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    order = orders_service.get_order(db, user, order_id)
    return _order_dict(order, tracking=True)


@router.post("/{order_id}/cancel", response_model=OrderOut, summary="Cancel an order")
def cancel_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    order = orders_service.cancel_order(db, user, order_id)
    return _order_dict(order)
