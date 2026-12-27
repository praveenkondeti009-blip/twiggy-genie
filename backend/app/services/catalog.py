"""Catalog services: restaurant listing, menus and dish search.

All filtering is deterministic and derived from structured dataset columns.
Free-text (names, descriptions) is searchable but never used for business
decisions. Delivery-ETA filtering is applied from the deterministic ETA service.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import ARRAY, String, cast, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.guardrails.allergens import normalize_allergens
from app.models import Dish, Restaurant
from app.services.eta import eta_for_cart

_RESTAURANT_SORTS = {
    "rating_desc": (lambda r: (r.rating, r.id), True),
    "rating_asc": (lambda r: (r.rating, r.id), False),
    "name_asc": (lambda r: (r.name.lower(), r.id), False),
}


def _diet_conditions(diet: str | None) -> list:
    """SQL conditions implementing the diet guardrail as a filter."""
    d = (diet or "").lower()
    if d == "veg":
        return [Dish.veg_type == "veg"]
    if d == "eggetarian":
        return [Dish.veg_type.in_(("veg", "egg"))]
    if d == "jain":
        return [Dish.veg_type == "veg", Dish.jain_friendly.is_(True)]
    return []


def _allergen_exclusion(condition, allergens: Iterable[str] | None):
    """Exclude dishes whose allergens intersect ``allergens`` (JSONB ``jsonb_exists_any``)."""
    norm = sorted(normalize_allergens(allergens or []))
    if not norm:
        return condition
    excluded = func.jsonb_exists_any(Dish.allergens, cast(norm, ARRAY(String)))
    return condition.where(excluded.is_(False))


def _paginate(items: list, page: int, page_size: int) -> list:
    start = max(page - 1, 0) * page_size
    return items[start : start + page_size]


def _dish_eta(dish: Dish, restaurant: Restaurant, user_lat, user_lng, user_city) -> int | None:
    return eta_for_cart(
        [dish.prep_minutes],
        restaurant.lat,
        restaurant.lng,
        user_lat,
        user_lng,
        user_city,
        restaurant_city=restaurant.city,
    )


def _apply_dish_filters(
    stmt,
    *,
    q: str | None,
    city: str | None,
    cuisine: str | None,
    diet: str | None,
    min_rating: float | None,
    max_price: int | None,
    spice_level: int | None,
    exclude_allergens: Iterable[str] | None,
    is_open: bool | None,
):
    if city:
        stmt = stmt.where(Restaurant.city == city)
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine == cuisine)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))
    for cond in _diet_conditions(diet):
        stmt = stmt.where(cond)
    if min_rating is not None:
        stmt = stmt.where(Dish.rating >= min_rating)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= spice_level)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Dish.name.ilike(like), Restaurant.name.ilike(like)))
    stmt = _allergen_exclusion(stmt, exclude_allergens)
    return stmt


def search_dishes(
    db: Session,
    *,
    q: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
    spice_level: int | None = None,
    exclude_allergens: Iterable[str] | None = None,
    max_eta: int | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    is_open: bool | None = None,
    sort: str = "rating_desc",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Dish], int]:
    """Search dishes across the catalog with combined filters. Returns (page, total)."""
    stmt = select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    stmt = _apply_dish_filters(
        stmt,
        q=q,
        city=city,
        cuisine=cuisine,
        diet=diet,
        min_rating=min_rating,
        max_price=max_price,
        spice_level=spice_level,
        exclude_allergens=exclude_allergens,
        is_open=is_open,
    )

    order_by = _dish_order_by(sort)
    if max_eta is None and order_by is not None and page_size < 1000:
        # Push ordering and pagination to the database so only a single page of
        # rows is transferred. This matters because the catalog is large and the
        # database may be remote (each over-fetched row costs a round-trip of
        # latency). ``joinedload`` loads the restaurant for the page's dishes.
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        page_stmt = (
            stmt.options(joinedload(Dish.restaurant))
            .order_by(*order_by)
            .offset(max(page - 1, 0) * page_size)
            .limit(page_size)
        )
        dishes = list(db.scalars(page_stmt).unique())
        for dish in dishes:
            dish.restaurant_name = dish.restaurant.name if dish.restaurant else None
            dish.eta_minutes = _dish_eta(dish, dish.restaurant, user_lat, user_lng, user_city)
        return dishes, int(total)

    # ETA-dependent filtering/sorting needs every matching dish in memory.
    dishes = list(db.scalars(stmt.options(joinedload(Dish.restaurant))).unique())
    for dish in dishes:
        dish.restaurant_name = dish.restaurant.name if dish.restaurant else None
        eta = _dish_eta(dish, dish.restaurant, user_lat, user_lng, user_city)
        dish.eta_minutes = eta
    if max_eta is not None:
        dishes = [d for d in dishes if d.eta_minutes is not None and d.eta_minutes <= max_eta]

    dishes.sort(key=_dish_sort_key(sort))
    return _paginate(dishes, page, page_size), len(dishes)


def _dish_order_by(sort: str):
    """SQL ORDER BY mirroring ``_dish_sort_key`` (or ``None`` when ETA-based)."""
    if sort == "price_asc":
        return (Dish.price.asc(), Dish.id.asc())
    if sort == "price_desc":
        return (Dish.price.desc(), Dish.id.asc())
    if sort == "name_asc":
        return (func.lower(Dish.name).asc(), Dish.id.asc())
    if sort == "eta_asc":
        return None
    return (Dish.rating.desc(), Dish.id.asc())


def _dish_sort_key(sort: str):
    if sort == "price_asc":
        return lambda d: (d.price, d.id)
    if sort == "price_desc":
        return lambda d: (-d.price, d.id)
    if sort == "name_asc":
        return lambda d: (d.name.lower(), d.id)
    if sort == "eta_asc":
        return lambda d: (getattr(d, "eta_minutes", 999), d.id)
    return lambda d: (-d.rating, d.id)


def list_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    is_open: bool | None = None,
    q: str | None = None,
    diet: str | None = None,
    max_price: int | None = None,
    exclude_allergens: Iterable[str] | None = None,
    max_eta: int | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    sort: str = "rating_desc",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Restaurant], int]:
    """List restaurants with filters. Dish-level filters keep restaurants that
    have at least one matching dish. Returns (page, total).
    """
    stmt = select(Restaurant)
    if city:
        stmt = stmt.where(Restaurant.city == city)
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine == cuisine)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))
    if q:
        stmt = stmt.where(Restaurant.name.ilike(f"%{q}%"))

    has_dish_filters = bool(diet) or max_price is not None or bool(list(exclude_allergens or []))
    if has_dish_filters:
        dish_stmt = select(Dish.id).where(Dish.restaurant_id == Restaurant.id)
        for cond in _diet_conditions(diet):
            dish_stmt = dish_stmt.where(cond)
        if max_price is not None:
            dish_stmt = dish_stmt.where(Dish.price <= max_price)
        dish_stmt = _allergen_exclusion(dish_stmt, exclude_allergens)
        stmt = stmt.where(dish_stmt.exists())

    if max_eta is None:
        # Push ordering and pagination to the database (see ``search_dishes``).
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        page_stmt = (
            stmt.order_by(*_restaurant_order_by(sort))
            .offset(max(page - 1, 0) * page_size)
            .limit(page_size)
        )
        return list(db.scalars(page_stmt).unique()), int(total)

    # ETA-dependent filtering needs every matching restaurant in memory.
    restaurants = list(db.scalars(stmt).unique())
    kept: list[Restaurant] = []
    for restaurant in restaurants:
        etas = [
            eta
            for d in restaurant.dishes
            if (
                eta := eta_for_cart(
                    [d.prep_minutes],
                    restaurant.lat,
                    restaurant.lng,
                    user_lat,
                    user_lng,
                    user_city,
                    restaurant_city=restaurant.city,
                )
            )
            is not None
        ]
        best = min(etas) if etas else None
        restaurant.eta_minutes = best
        if best is not None and best <= max_eta:
            kept.append(restaurant)
    restaurants = kept

    sort_key, reverse = _RESTAURANT_SORTS.get(sort, _RESTAURANT_SORTS["rating_desc"])
    restaurants.sort(key=sort_key, reverse=reverse)
    return _paginate(restaurants, page, page_size), len(restaurants)


def _restaurant_order_by(sort: str):
    """SQL ORDER BY mirroring ``_RESTAURANT_SORTS``."""
    if sort == "rating_asc":
        return (Restaurant.rating.asc(), Restaurant.id.asc())
    if sort == "name_asc":
        return (func.lower(Restaurant.name).asc(), Restaurant.id.asc())
    return (Restaurant.rating.desc(), Restaurant.id.desc())


def get_restaurant(db: Session, restaurant_id: str) -> Restaurant | None:
    return db.get(Restaurant, restaurant_id)


def get_menu(
    db: Session,
    restaurant_id: str,
    *,
    diet: str | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
    spice_level: int | None = None,
    exclude_allergens: Iterable[str] | None = None,
    max_eta: int | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    sort: str = "name_asc",
    page: int = 1,
    page_size: int = 100,
) -> tuple[list[Dish], int]:
    """Return a restaurant's menu with optional filters. Returns (page, total)."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        return [], 0

    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
    for cond in _diet_conditions(diet):
        stmt = stmt.where(cond)
    if min_rating is not None:
        stmt = stmt.where(Dish.rating >= min_rating)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= spice_level)
    stmt = _allergen_exclusion(stmt, exclude_allergens)

    dishes = list(db.scalars(stmt).unique())
    for dish in dishes:
        dish.restaurant = restaurant
        dish.restaurant_name = restaurant.name
        dish.eta_minutes = _dish_eta(dish, restaurant, user_lat, user_lng, user_city)

    if max_eta is not None:
        dishes = [d for d in dishes if d.eta_minutes is not None and d.eta_minutes <= max_eta]

    dishes.sort(key=_dish_sort_key(sort))
    return _paginate(dishes, page, page_size), len(dishes)
