"""Order schemas: preview, confirmation, placement, tracking."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class OrderPreviewRequest(BaseModel):
    budget: int | None = Field(default=None, ge=0)
    delivery_address: str | None = Field(default=None, max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class ValidationResult(BaseModel):
    rule: str
    ok: bool
    message: str


class OrderPreviewLine(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str] = Field(default_factory=list)


class OrderPreviewOut(BaseModel):
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    items: list[OrderPreviewLine]
    item_count: int
    subtotal: int
    delivery_fee: int
    platform_fee: int
    tax_amount: int
    total_amount: int
    eta_minutes: int
    delivery_address: str | None
    validations: list[ValidationResult]
    can_place: bool
    requires_extra_approval: bool
    confirmation_id: str | None
    expires_at: datetime | None


class ConfirmationRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=64)


class PlaceOrderRequest(ConfirmationRequest):
    pass


class ApprovalOut(BaseModel):
    confirmation_id: str
    extra_approved: bool
    expires_at: datetime


class OrderItemOut(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderOut(BaseModel):
    id: int
    restaurant_id: str
    restaurant_name: str
    status: str
    subtotal: int
    delivery_fee: int
    platform_fee: int
    tax_amount: int
    total_amount: int
    eta_minutes: int
    delivery_address: str | None
    placed_at: datetime
    accepted_at: datetime | None
    preparing_at: datetime | None
    out_for_delivery_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    items: list[OrderItemOut]
    cancellable: bool


class OrderTrackingOut(OrderOut):
    next_status: str | None
