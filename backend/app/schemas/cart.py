"""Cart schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CartItemAdd(BaseModel):
    dish_id: str = Field(min_length=1, max_length=8)
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdate(BaseModel):
    quantity: int | None = Field(default=None, ge=1, le=50)
    new_dish_id: str | None = Field(default=None, min_length=1, max_length=8)


class CartLineOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str] = Field(default_factory=list)


class CartOut(BaseModel):
    cart_id: int
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartLineOut]
    item_count: int
    eta_minutes: int | None
    subtotal: int
    delivery_fee: int
    platform_fee: int
    tax_amount: int
    total_amount: int
