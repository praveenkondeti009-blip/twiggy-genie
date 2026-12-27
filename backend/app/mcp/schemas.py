"""Typed input/output schemas for the MCP tools.

Every tool declares both an input schema (derived from its typed parameters)
and a structured output schema (a Pydantic model returned by the tool). This
keeps the MCP contract machine-readable for AI clients and evaluators.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AppliedPreferences(BaseModel):
    """The authenticated user preferences automatically enforced on a call."""

    diet: str | None = None
    allergens: list[str] = Field(default_factory=list)
    city: str | None = None
    budget: int | None = None


class ValidationResult(BaseModel):
    rule: str
    ok: bool
    message: str


class DishSummary(BaseModel):
    id: str
    name: str
    restaurant_id: str
    restaurant_name: str | None = None
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None = None


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    is_open: bool
    price_band: int
    eta_minutes: int | None = None


class RestaurantSearchResult(RestaurantSummary):
    matching_dishes: list[DishSummary] = Field(default_factory=list)


class SearchRestaurantsOut(BaseModel):
    applied_preferences: AppliedPreferences
    count: int
    total: int
    page: int
    page_size: int
    results: list[RestaurantSearchResult]


class GetMenuOut(BaseModel):
    restaurant: RestaurantSummary
    applied_preferences: AppliedPreferences
    count: int
    total: int
    items: list[DishSummary]


class CartLineOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str] = Field(default_factory=list)


class CartViewOut(BaseModel):
    cart_id: int
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartLineOut]
    item_count: int
    eta_minutes: int | None = None
    subtotal: int
    delivery_fee: int
    platform_fee: int
    tax_amount: int
    total_amount: int
    validations: list[ValidationResult] = Field(default_factory=list)
    can_place: bool = False


class CartMutationOut(BaseModel):
    message: str
    cart: CartViewOut


class PreviewOrderOut(BaseModel):
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    items: list[CartLineOut]
    item_count: int
    subtotal: int
    delivery_fee: int
    platform_fee: int
    tax_amount: int
    total_amount: int
    eta_minutes: int
    delivery_address: str | None = None
    validations: list[ValidationResult]
    can_place: bool
    requires_extra_approval: bool
    confirmation_id: str | None = None
    expires_at: datetime | None = None


class HighValueApprovalOut(BaseModel):
    confirmation_id: str
    extra_approved: bool
    expires_at: datetime
    message: str


class OrderLineOut(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class PlaceOrderOut(BaseModel):
    order_id: int
    status: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLineOut]
    subtotal: int
    delivery_fee: int
    platform_fee: int
    tax_amount: int
    total_amount: int
    eta_minutes: int
    placed_at: datetime


class StatusEvent(BaseModel):
    status: str
    at: datetime


class TrackOrderOut(BaseModel):
    order_id: int
    status: str
    status_history: list[StatusEvent]
    next_status: str | None = None
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLineOut]
    subtotal: int
    delivery_fee: int
    platform_fee: int
    tax_amount: int
    total_amount: int
    eta_minutes: int
    delivery_address: str | None = None
    placed_at: datetime
    accepted_at: datetime | None = None
    preparing_at: datetime | None = None
    out_for_delivery_at: datetime | None = None
    delivered_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellable: bool


class CancelOrderOut(BaseModel):
    order_id: int
    status: str
    cancelled: bool
    message: str
    cancelled_at: datetime | None = None


class CartItemInput(BaseModel):
    """A single dish + quantity used by ``add_to_cart``."""

    dish_id: str = Field(min_length=1, max_length=8)
    quantity: int = Field(default=1, ge=1, le=50)
