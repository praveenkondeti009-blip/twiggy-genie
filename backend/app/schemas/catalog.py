"""Catalog schemas: restaurants, dishes and menus."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.guardrails.injection import sanitize_text


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    eta_minutes: int | None = None

    @field_validator("description")
    @classmethod
    def _sanitize_description(cls, value: str) -> str:
        # Descriptions are untrusted data: neutralise any injection text.
        return sanitize_text(value)


class DishOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    restaurant_name: str | None = None
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None = None


class RestaurantDetailOut(RestaurantOut):
    dish_count: int = 0
