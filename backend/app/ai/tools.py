"""Tool contracts exposed to the LLM, and the deterministic execution policy.

Only non-order-placing tools are bound to the model. ``place_order`` and
``approve_high_value_order`` are never bound (and are additionally refused by
the executor) so the model can never autonomously finalise a purchase — this is
the deterministic execution gate required by the Phase 4 safety spec.

The tool functions themselves are stubs: the actual work is performed by the
real MCP client (see :mod:`app.ai.mcp_client`). The stubs exist purely to
advertise typed JSON schemas and descriptions to Gemini.
"""

from __future__ import annotations

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

# Tools the model must never execute autonomously.
GATED_TOOLS = frozenset({"place_order", "approve_high_value_order"})


# --- argument schemas ------------------------------------------------------


class EmptyArgs(BaseModel):
    """No arguments."""


class SearchRestaurantsArgs(BaseModel):
    city: str | None = Field(default=None, description="City to search in.")
    cuisine: str | None = Field(default=None, description="Cuisine, e.g. 'North Indian'.")
    diet: str | None = Field(default=None, description="One of veg, nonveg, jain, eggetarian.")
    max_price: int | None = Field(default=None, description="Maximum dish price in rupees.")
    budget: int | None = Field(default=None, description="Total budget in rupees.")
    min_rating: float | None = Field(default=None, description="Minimum restaurant rating.")
    spice_level: int | None = Field(default=None, description="Maximum spice level (0-3).")
    exclude_allergens: list[str] | None = Field(
        default=None, description="Allergens to exclude, e.g. ['peanut']."
    )
    max_eta: int | None = Field(default=None, description="Maximum delivery ETA in minutes.")
    is_open: bool | None = Field(default=None, description="Only open restaurants (default true).")
    query: str | None = Field(default=None, description="Free-text keyword, e.g. 'biryani'.")
    page: int = Field(default=1, description="Page number (1-based).")
    page_size: int = Field(default=5, description="Results per page.")


class GetMenuArgs(BaseModel):
    restaurant_id: str = Field(description="Original restaurant id, e.g. 'R001'.")
    diet: str | None = Field(default=None, description="One of veg, nonveg, jain, eggetarian.")
    max_price: int | None = Field(default=None, description="Maximum dish price in rupees.")
    spice_level: int | None = Field(default=None, description="Maximum spice level (0-3).")
    min_rating: float | None = Field(default=None, description="Minimum dish rating.")
    exclude_allergens: list[str] | None = Field(default=None, description="Allergens to exclude.")
    max_eta: int | None = Field(default=None, description="Maximum delivery ETA in minutes.")
    sort: str = Field(default="name_asc", description="name_asc, price_asc, price_desc, eta_asc.")
    page: int = Field(default=1, description="Page number (1-based).")
    page_size: int = Field(default=50, description="Results per page.")


class CartItemArg(BaseModel):
    dish_id: str = Field(description="Original dish id, e.g. 'D0001'.")
    quantity: int = Field(default=1, ge=1, le=50, description="Quantity to add.")


class AddToCartArgs(BaseModel):
    dish_id: str | None = Field(default=None, description="Single dish id to add.")
    quantity: int = Field(default=1, ge=1, le=50, description="Quantity for 'dish_id'.")
    items: list[CartItemArg] | None = Field(
        default=None, description="Alternatively, a list of {dish_id, quantity}."
    )


class UpdateCartItemArgs(BaseModel):
    dish_id: str = Field(description="Existing dish id in the cart.")
    quantity: int | None = Field(default=None, ge=1, le=50, description="New quantity.")
    new_dish_id: str | None = Field(default=None, description="Replace with this dish id.")


class RemoveFromCartArgs(BaseModel):
    dish_id: str = Field(description="Dish id to remove from the cart.")


class PreviewOrderArgs(BaseModel):
    budget: int | None = Field(default=None, description="Budget override in rupees.")
    delivery_address: str | None = Field(default=None, description="Delivery address.")
    lat: float | None = Field(default=None, description="Latitude.")
    lng: float | None = Field(default=None, description="Longitude.")


class TrackOrderArgs(BaseModel):
    order_id: int = Field(description="Order id to track.")


class CancelOrderArgs(BaseModel):
    order_id: int = Field(description="Order id to cancel.")


def _stub(*_args, **_kwargs) -> str:
    """Placeholder: real execution happens through the MCP client."""
    return ""


def _spec(name: str, description: str, args_schema: type[BaseModel]) -> StructuredTool:
    return StructuredTool.from_function(
        func=_stub,
        name=name,
        description=description,
        args_schema=args_schema,
    )


# The tools bound to the LLM (order placement tools intentionally excluded).
AGENT_TOOL_SPECS: list[StructuredTool] = [
    _spec(
        "search_restaurants",
        "Search restaurants by city, cuisine, diet, price/budget, rating, spice level, "
        "allergens and maximum delivery ETA. The user's saved diet, allergens and city are "
        "applied automatically, and closed restaurants are excluded.",
        SearchRestaurantsArgs,
    ),
    _spec(
        "get_menu",
        "Get a restaurant's menu by its original restaurant id, with filters for diet, "
        "allergens, price, spice level and preparation/delivery time.",
        GetMenuArgs,
    ),
    _spec(
        "add_to_cart",
        "Add dishes (original dish ids + quantities) to the user's cart. Availability, "
        "allergen, dietary, quantity and budget rules are validated server-side.",
        AddToCartArgs,
    ),
    _spec(
        "view_cart",
        "Return the user's current cart with items, quantities, restaurant, server-calculated "
        "prices, fees, total, ETA and validation status.",
        EmptyArgs,
    ),
    _spec(
        "update_cart_item",
        "Update a cart item's quantity and/or replace it with another dish.",
        UpdateCartItemArgs,
    ),
    _spec("remove_from_cart", "Remove a dish from the cart by dish id.", RemoveFromCartArgs),
    _spec("clear_cart", "Remove every item from the cart.", EmptyArgs),
    _spec(
        "preview_order",
        "Validate the cart and return a full order preview (line items, fees, total, ETA, "
        "validation results). Use this to show the user what they are about to confirm.",
        PreviewOrderArgs,
    ),
    _spec(
        "track_order",
        "Track one of the user's orders: current status, full status history and ETA.",
        TrackOrderArgs,
    ),
    _spec(
        "cancel_order",
        "Cancel one of the user's own orders while it is still eligible (placed or accepted).",
        CancelOrderArgs,
    ),
]

AGENT_TOOL_NAMES = frozenset(tool.name for tool in AGENT_TOOL_SPECS)
