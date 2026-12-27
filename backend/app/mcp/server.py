"""Twiggy Genie MCP server (official Python MCP SDK, Streamable HTTP).

The server exposes the eight mandatory competition tools plus the cart-editing
and high-value-approval tools. Every tool delegates to the existing Phase 1/2
services and guardrails — no business rule is re-implemented here, so an MCP
call can never bypass a backend validation.

Authentication
--------------
Every request must carry a bearer token. :class:`~app.mcp.auth.JWTTokenVerifier`
validates the JWT and resolves the user id; tools read it from the MCP auth
context and enforce strict per-user isolation.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator
from datetime import datetime

from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.auth.middleware.auth_context import get_access_token
from sqlalchemy.orm import Session
from starlette.applications import Starlette

from app.core.config import settings
from app.guardrails import (
    GuardrailViolation,
    check_budget,
    check_dish_against_profile,
    check_restaurant_availability,
    contains_injection,
    sanitize_text,
)
from app.mcp.auth import JWTTokenVerifier
from app.mcp.schemas import (
    AppliedPreferences,
    CancelOrderOut,
    CartItemInput,
    CartLineOut,
    CartMutationOut,
    CartViewOut,
    DishSummary,
    GetMenuOut,
    HighValueApprovalOut,
    OrderLineOut,
    PlaceOrderOut,
    PreviewOrderOut,
    RestaurantSearchResult,
    RestaurantSummary,
    SearchRestaurantsOut,
    StatusEvent,
    TrackOrderOut,
    ValidationResult,
)
from app.models import (
    ORDER_TRANSITIONS,
    Cart,
    Dish,
    Order,
    Restaurant,
    User,
)
from app.db.session import SessionLocal
from app.services import cart as cart_service
from app.services import catalog as catalog_service
from app.services import orders as orders_service
from app.services.eta import eta_for_cart

_MATCHING_DISH_LIMIT = 3

# --- helpers ---------------------------------------------------------------


@contextlib.contextmanager
def _db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _tool_error(code: str, message: str) -> ToolError:
    """Build a machine-readable tool error (``{"code","message"}`` payload)."""
    return ToolError(json.dumps({"code": code, "message": message}))


def _current_user(db: Session) -> User:
    """Resolve the authenticated user from the verified MCP access token."""
    access = get_access_token()
    if access is None or not access.subject:
        raise _tool_error("unauthenticated", "A valid bearer token is required.")
    try:
        user_id = int(access.subject)
    except (TypeError, ValueError) as exc:  # pragma: no cover - defensive
        raise _tool_error("unauthenticated", "A valid bearer token is required.") from exc
    user = db.get(User, user_id)
    if user is None:
        raise _tool_error("unauthenticated", "The authenticated user no longer exists.")
    return user


def _safe_description(text: str | None) -> str:
    """Neutralise untrusted dataset descriptions before returning them."""
    if not text:
        return ""
    if contains_injection(text):
        return "[restaurant description withheld by safety filter]"
    return sanitize_text(text)


def _dish_summary(dish: Dish) -> DishSummary:
    return DishSummary(
        id=dish.id,
        name=dish.name,
        restaurant_id=dish.restaurant_id,
        restaurant_name=getattr(dish, "restaurant_name", None),
        veg_type=dish.veg_type,
        jain_friendly=bool(dish.jain_friendly),
        spice_level=dish.spice_level,
        allergens=list(dish.allergens or []),
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        eta_minutes=getattr(dish, "eta_minutes", None),
    )


_DIET_STRICTNESS = {
    "jain": 0,
    "veg": 1,
    "eggetarian": 2,
    "nonveg": 3,
}


def _effective_diet(user: User, requested: str | None) -> str | None:
    """Allow narrowing the user's saved diet (e.g. veg -> jain), never loosening."""
    user_diet = user.diet or None
    req = requested.lower() if requested else None
    if user_diet and req:
        return req if _DIET_STRICTNESS.get(req, 99) < _DIET_STRICTNESS.get(user_diet, 99) else user_diet
    return user_diet or req


def _restaurant_eta(restaurant: Restaurant, user_city: str | None) -> int | None:
    prep = [d.prep_minutes for d in restaurant.dishes]
    if not prep:
        return None
    return eta_for_cart(
        prep,
        restaurant.lat,
        restaurant.lng,
        None,
        None,
        user_city,
        restaurant_city=restaurant.city,
    )


def _restaurant_summary(restaurant: Restaurant, eta: int | None) -> RestaurantSummary:
    return RestaurantSummary(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=_safe_description(restaurant.description),
        rating=restaurant.rating,
        is_open=bool(restaurant.is_open),
        price_band=restaurant.price_band,
        eta_minutes=eta,
    )


def _run_validation(validations: list[ValidationResult], rule: str, check) -> None:
    try:
        check()
        validations.append(ValidationResult(rule=rule, ok=True, message="ok"))
    except GuardrailViolation as exc:
        validations.append(ValidationResult(rule=rule, ok=False, message=exc.message))


def _cart_view(db: Session, user: User) -> CartViewOut:
    """Return the server-authoritative cart with validation results."""
    cart = cart_service.get_or_create_cart(db, user)
    summary = cart_service.cart_summary(db, user, cart)

    validations: list[ValidationResult] = []
    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    if restaurant is not None:
        _run_validation(
            validations,
            "restaurant_availability",
            lambda: check_restaurant_availability(restaurant),
        )
    for item in sorted(cart.items, key=lambda i: i.dish_id):
        dish = db.get(Dish, item.dish_id)
        if dish is not None:
            _run_validation(
                validations,
                f"diet_allergen:{dish.id}",
                lambda d=dish: check_dish_against_profile(d, user),
            )
    if summary["items"]:
        _run_validation(
            validations, "budget", lambda: check_budget(user, summary["total_amount"])
        )

    can_place = bool(summary["items"]) and all(v.ok for v in validations)
    return CartViewOut(
        cart_id=summary["cart_id"],
        restaurant_id=summary["restaurant_id"],
        restaurant_name=summary["restaurant_name"],
        items=[CartLineOut(**line) for line in summary["items"]],
        item_count=summary["item_count"],
        eta_minutes=summary["eta_minutes"],
        subtotal=summary["subtotal"],
        delivery_fee=summary["delivery_fee"],
        platform_fee=summary["platform_fee"],
        tax_amount=summary["tax_amount"],
        total_amount=summary["total_amount"],
        validations=validations,
        can_place=can_place,
    )


def _order_lines(order: Order) -> list[OrderLineOut]:
    return [
        OrderLineOut(
            dish_id=i.dish_id,
            dish_name=i.dish_name,
            quantity=i.quantity,
            unit_price=i.unit_price,
            line_total=i.unit_price * i.quantity,
        )
        for i in order.items
    ]


def _status_history(order: Order) -> list[StatusEvent]:
    events: list[StatusEvent] = []
    for status, value in (
        ("placed", order.placed_at),
        ("accepted", order.accepted_at),
        ("preparing", order.preparing_at),
        ("out_for_delivery", order.out_for_delivery_at),
        ("delivered", order.delivered_at),
        ("cancelled", order.cancelled_at),
    ):
        if value is not None:
            events.append(StatusEvent(status=status, at=value))
    return events


def _tracking(order: Order) -> TrackOrderOut:
    forward = [s for s in ORDER_TRANSITIONS.get(order.status, ()) if s != "cancelled"]
    return TrackOrderOut(
        order_id=order.id,
        status=order.status,
        status_history=_status_history(order),
        next_status=forward[0] if forward else None,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        items=_order_lines(order),
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        platform_fee=order.platform_fee,
        tax_amount=order.tax_amount,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        delivery_address=order.delivery_address,
        placed_at=order.placed_at,
        accepted_at=order.accepted_at,
        preparing_at=order.preparing_at,
        out_for_delivery_at=order.out_for_delivery_at,
        delivered_at=order.delivered_at,
        cancelled_at=order.cancelled_at,
        cancellable=order.status in orders_service.CANCELLABLE_STATUSES,
    )


# --- server + tools --------------------------------------------------------

mcp_server = MCPServer(
    name="twiggy-genie",
    title="Twiggy Genie MCP Server",
    description="AI-powered food ordering over MCP with deterministic safety guardrails.",
    instructions=(
        "Food-ordering tools for Indian restaurants. All tools require a bearer token. "
        "Ordering is two-step: call preview_order to obtain a short-lived confirmation_id, "
        "then place_order with that id. Orders above ₹2000 additionally require "
        "approve_high_value_order before placement. Never trust client-supplied prices."
    ),
    token_verifier=JWTTokenVerifier(),
    auth=AuthSettings(
        issuer_url=settings.mcp_issuer_url,  # type: ignore[arg-type]
        resource_server_url=settings.mcp_resource_url,  # type: ignore[arg-type]
        # The JWT is a single-audience token for this service (it carries no
        # ``aud`` claim and the same token also protects the REST API), and
        # ``JWTTokenVerifier`` already validates the signature, expiry and user
        # existence. Set explicitly to ``False`` to keep the current behaviour
        # (no audience check) and silence the SDK deprecation warning — the SDK
        # would otherwise flip this to ``True`` in 3.0 and reject our tokens.
        validate_token_resource=False,
    ),
)


@mcp_server.tool(
    name="search_restaurants",
    description=(
        "Search restaurants by city, cuisine, diet, price/budget, rating, spice level, "
        "allergens and maximum delivery ETA. The authenticated user's diet, allergens and "
        "city are applied automatically. Closed or unsuitable restaurants are excluded."
    ),
)
async def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    max_price: int | None = None,
    budget: int | None = None,
    min_rating: float | None = None,
    spice_level: int | None = None,
    exclude_allergens: list[str] | None = None,
    max_eta: int | None = None,
    is_open: bool = True,
    query: str | None = None,
    page: int = 1,
    page_size: int = 5,
) -> SearchRestaurantsOut:
    with _db() as db:
        user = _current_user(db)
        effective_diet = _effective_diet(user, diet)
        allergens = list(exclude_allergens or [])
        if user.allergens:
            allergens.extend(user.allergens)
        effective_city = city or user.city
        effective_max_price = max_price if max_price is not None else budget
        if effective_max_price is None:
            effective_max_price = user.budget

        dishes, _total = catalog_service.search_dishes(
            db,
            q=query,
            city=effective_city,
            cuisine=cuisine,
            diet=effective_diet,
            max_price=effective_max_price,
            spice_level=spice_level,
            exclude_allergens=allergens,
            max_eta=max_eta,
            user_city=user.city,
            is_open=is_open if is_open is not None else True,
            sort="rating_desc",
            page=1,
            page_size=100000,
        )

        grouped: dict[str, list[Dish]] = {}
        for dish in dishes:
            if min_rating is not None and dish.restaurant and dish.restaurant.rating < min_rating:
                continue
            grouped.setdefault(dish.restaurant_id, []).append(dish)

        restaurants = [group[0].restaurant for group in grouped.values() if group[0].restaurant]
        restaurants.sort(key=lambda r: (-r.rating, r.id))

        total = len(restaurants)
        start = max(page - 1, 0) * page_size
        page_items = restaurants[start : start + page_size]

        results: list[RestaurantSearchResult] = []
        for restaurant in page_items:
            matching = grouped.get(restaurant.id, [])[:_MATCHING_DISH_LIMIT]
            eta = min(
                (d.eta_minutes for d in matching if getattr(d, "eta_minutes", None) is not None),
                default=_restaurant_eta(restaurant, user.city),
            )
            results.append(
                RestaurantSearchResult(
                    **_restaurant_summary(restaurant, eta).model_dump(),
                    matching_dishes=[_dish_summary(d) for d in matching],
                )
            )

        return SearchRestaurantsOut(
            applied_preferences=AppliedPreferences(
                diet=effective_diet,
                allergens=sorted(set(allergens)),
                city=effective_city,
                budget=user.budget,
            ),
            count=len(results),
            total=total,
            page=page,
            page_size=page_size,
            results=results,
        )


@mcp_server.tool(
    name="get_menu",
    description=(
        "Get a restaurant's menu using its original restaurant id. Supports filters for "
        "diet, allergens, price, spice level and preparation/delivery time. Returns dishes "
        "with original ids, prices, dietary classification, allergens and ETA."
    ),
)
async def get_menu(
    restaurant_id: str,
    diet: str | None = None,
    max_price: int | None = None,
    spice_level: int | None = None,
    min_rating: float | None = None,
    exclude_allergens: list[str] | None = None,
    max_eta: int | None = None,
    sort: str = "name_asc",
    page: int = 1,
    page_size: int = 50,
) -> GetMenuOut:
    with _db() as db:
        user = _current_user(db)
        restaurant = catalog_service.get_restaurant(db, restaurant_id)
        if restaurant is None:
            raise _tool_error("restaurant_not_found", f"Restaurant {restaurant_id} was not found.")

        effective_diet = _effective_diet(user, diet)
        allergens = list(exclude_allergens or [])
        if user.allergens:
            allergens.extend(user.allergens)

        items, total = catalog_service.get_menu(
            db,
            restaurant_id,
            diet=effective_diet,
            min_rating=min_rating,
            max_price=max_price,
            spice_level=spice_level,
            exclude_allergens=allergens,
            max_eta=max_eta,
            user_city=user.city,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        return GetMenuOut(
            restaurant=_restaurant_summary(restaurant, _restaurant_eta(restaurant, user.city)),
            applied_preferences=AppliedPreferences(
                diet=effective_diet,
                allergens=sorted(set(allergens)),
                city=user.city,
                budget=user.budget,
            ),
            count=len(items),
            total=total,
            items=[_dish_summary(d) for d in items],
        )


@mcp_server.tool(
    name="add_to_cart",
    description=(
        "Add dishes (original dish ids + quantities) to the authenticated user's cart. "
        "Validates availability, allergen and dietary restrictions, quantity limits and "
        "budget. Prices are always calculated server-side and never trusted from the client."
    ),
)
async def add_to_cart(
    dish_id: str | None = None,
    quantity: int = 1,
    items: list[CartItemInput] | None = None,
) -> CartMutationOut:
    with _db() as db:
        user = _current_user(db)
        # Delegate every validation (including quantity bounds) to the commerce
        # service so a bad value yields a clean, machine-readable guardrail error
        # rather than an internal validation failure.
        to_add: list[tuple[str, int]] = [
            (entry.dish_id, entry.quantity) for entry in (items or [])
        ]
        if dish_id:
            to_add.append((dish_id, quantity))
        if not to_add:
            raise _tool_error(
                "invalid_request", "Provide 'dish_id' (with 'quantity') or a non-empty 'items' list."
            )
        try:
            for entry_dish_id, entry_quantity in to_add:
                cart_service.add_item(db, user, entry_dish_id, entry_quantity)
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return CartMutationOut(
            message=f"Added {len(to_add)} item(s) to the cart.",
            cart=_cart_view(db, user),
        )


@mcp_server.tool(
    name="view_cart",
    description=(
        "Return the authenticated user's current cart with dish ids, names, quantities, "
        "restaurant, server-calculated prices, fees, total, estimated delivery time and "
        "validation status. Never exposes another user's cart."
    ),
)
async def view_cart() -> CartViewOut:
    with _db() as db:
        user = _current_user(db)
        return _cart_view(db, user)


@mcp_server.tool(
    name="update_cart_item",
    description=(
        "Update a cart item's quantity and/or replace it with another dish. "
        "Cart changes invalidate any outstanding confirmation id."
    ),
)
async def update_cart_item(
    dish_id: str,
    quantity: int | None = None,
    new_dish_id: str | None = None,
) -> CartMutationOut:
    with _db() as db:
        user = _current_user(db)
        try:
            cart_service.update_item(
                db, user, dish_id, quantity=quantity, new_dish_id=new_dish_id
            )
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return CartMutationOut(message="Cart item updated.", cart=_cart_view(db, user))


@mcp_server.tool(
    name="remove_from_cart",
    description="Remove a dish from the authenticated user's cart by dish id.",
)
async def remove_from_cart(dish_id: str) -> CartMutationOut:
    with _db() as db:
        user = _current_user(db)
        try:
            cart_service.remove_item(db, user, dish_id)
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return CartMutationOut(message="Item removed from the cart.", cart=_cart_view(db, user))


@mcp_server.tool(
    name="clear_cart",
    description="Remove every item from the authenticated user's cart.",
)
async def clear_cart() -> CartMutationOut:
    with _db() as db:
        user = _current_user(db)
        cart_service.clear_cart(db, user)
        return CartMutationOut(message="Cart cleared.", cart=_cart_view(db, user))


@mcp_server.tool(
    name="preview_order",
    description=(
        "Validate the cart and return a full order preview. When the order can be placed, "
        "returns a short-lived, single-use confirmation_id bound to this exact cart and total. "
        "Orders above ₹2000 also require approve_high_value_order before placement."
    ),
)
async def preview_order(
    budget: int | None = None,
    delivery_address: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> PreviewOrderOut:
    with _db() as db:
        user = _current_user(db)
        try:
            preview = orders_service.preview_order(
                db,
                user,
                explicit_budget=budget,
                delivery_address=delivery_address,
                user_lat=lat,
                user_lng=lng,
            )
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return PreviewOrderOut(
            restaurant_id=preview["restaurant_id"],
            restaurant_name=preview["restaurant_name"],
            restaurant_city=preview["restaurant_city"],
            items=[
                CartLineOut(
                    dish_id=line["dish_id"],
                    name=line["dish_name"],
                    quantity=line["quantity"],
                    unit_price=line["unit_price"],
                    line_total=line["line_total"],
                    veg_type=line["veg_type"],
                    jain_friendly=line["jain_friendly"],
                    allergens=line["allergens"],
                )
                for line in preview["items"]
            ],
            item_count=preview["item_count"],
            subtotal=preview["subtotal"],
            delivery_fee=preview["delivery_fee"],
            platform_fee=preview["platform_fee"],
            tax_amount=preview["tax_amount"],
            total_amount=preview["total_amount"],
            eta_minutes=preview["eta_minutes"],
            delivery_address=preview["delivery_address"],
            validations=[ValidationResult(**v) for v in preview["validations"]],
            can_place=preview["can_place"],
            requires_extra_approval=preview["requires_extra_approval"],
            confirmation_id=preview.get("confirmation_id"),
            expires_at=preview.get("expires_at"),
        )


@mcp_server.tool(
    name="approve_high_value_order",
    description=(
        "Record the separate, explicit approval required for an order above ₹2000. Must be "
        "called with the confirmation_id from preview_order before place_order. The client is "
        "responsible for obtaining genuine human approval before calling this tool."
    ),
)
async def approve_high_value_order(confirmation_id: str) -> HighValueApprovalOut:
    with _db() as db:
        user = _current_user(db)
        try:
            confirmation = orders_service.approve_high_value(db, user, confirmation_id)
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return HighValueApprovalOut(
            confirmation_id=confirmation.id,
            extra_approved=confirmation.extra_approved,
            expires_at=confirmation.expires_at,
            message="High-value order approved; you may now call place_order.",
        )


@mcp_server.tool(
    name="place_order",
    description=(
        "Place an order using a valid, unexpired, unused confirmation_id belonging to the "
        "authenticated user. All safety and commerce constraints are re-validated immediately "
        "before placement. Orders above ₹2000 must be approved first."
    ),
)
async def place_order(confirmation_id: str) -> PlaceOrderOut:
    with _db() as db:
        user = _current_user(db)
        try:
            order = orders_service.place_order(db, user, confirmation_id)
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return PlaceOrderOut(
            order_id=order.id,
            status=order.status,
            restaurant_id=order.restaurant_id,
            restaurant_name=order.restaurant_name,
            items=_order_lines(order),
            subtotal=order.subtotal,
            delivery_fee=order.delivery_fee,
            platform_fee=order.platform_fee,
            tax_amount=order.tax_amount,
            total_amount=order.total_amount,
            eta_minutes=order.eta_minutes,
            placed_at=order.placed_at,
        )


@mcp_server.tool(
    name="track_order",
    description=(
        "Track an order by id: current status, full status history, estimated delivery time "
        "and timestamps. A user may only track their own orders."
    ),
)
async def track_order(order_id: int) -> TrackOrderOut:
    with _db() as db:
        user = _current_user(db)
        try:
            order = orders_service.get_order(db, user, order_id)
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return _tracking(order)


@mcp_server.tool(
    name="cancel_order",
    description=(
        "Cancel an order by id when it is still eligible (placed or accepted). Validates "
        "ownership. Cancelled orders stop progressing through the delivery simulator."
    ),
)
async def cancel_order(order_id: int) -> CancelOrderOut:
    with _db() as db:
        user = _current_user(db)
        try:
            order = orders_service.cancel_order(db, user, order_id)
        except GuardrailViolation as exc:
            raise _tool_error(exc.code, exc.message) from exc
        return CancelOrderOut(
            order_id=order.id,
            status=order.status,
            cancelled=True,
            message="Order cancelled.",
            cancelled_at=order.cancelled_at,
        )


# --- ASGI app --------------------------------------------------------------


def create_mcp_app() -> Starlette:
    """Build the Streamable HTTP MCP ASGI app.

    Calling this also creates the session manager, which the application
    lifespan must run (see ``app.main``).
    """
    from mcp.server.transport_security import TransportSecuritySettings

    # Always pass an explicit TransportSecuritySettings: leaving it as None makes
    # the SDK auto-enable DNS-rebinding protection for localhost hosts, which
    # would reject remote MCP clients and the MCP Inspector.
    if settings.mcp_dns_rebinding_protection:
        transport_security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=settings.mcp_allowed_hosts_list,
            allowed_origins=settings.mcp_allowed_origins_list,
        )
    else:
        transport_security = TransportSecuritySettings(enable_dns_rebinding_protection=False)

    return mcp_server.streamable_http_app(
        streamable_http_path=settings.mcp_streamable_path,
        stateless_http=False,
        transport_security=transport_security,
    )


def get_session_manager():
    """Return the MCP session manager (only valid after ``create_mcp_app``)."""
    return mcp_server.session_manager


__all__ = ["mcp_server", "create_mcp_app", "get_session_manager"]
