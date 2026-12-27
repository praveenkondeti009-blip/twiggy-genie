"""Catalog endpoints: restaurants, restaurant detail, menus and dish search.

These endpoints are usable anonymously, but when a valid token is supplied the
authenticated user's diet and allergens are enforced as search constraints — so
a preference can never be loosened by query parameters.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_optional
from app.core.cache import TTLCache, cached_call
from app.core.config import settings
from app.db.session import get_db
from app.models import Dish, Restaurant, User
from app.schemas.catalog import DishOut, RestaurantDetailOut, RestaurantOut
from app.schemas.common import Page
from app.services import catalog as catalog_service

router = APIRouter(tags=["catalog"])

# The catalog is static reference data, so listing/search responses are memoised
# briefly. Keys include the *effective* (post-guardrail) parameters, so a cached
# response can never widen a user's diet/allergen constraints.
_catalog_cache = TTLCache(settings.catalog_cache_ttl_seconds)


def _cached(key: tuple, producer):
    """Return a memoised catalog payload, or compute and store it."""
    if not settings.catalog_cache_enabled:
        return producer()
    return cached_call(_catalog_cache, key, producer)


def _page(items: list, total: int, page: int, page_size: int) -> dict:
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
    }


_DIET_STRICTNESS = {
    "jain": 0,
    "veg": 1,
    "eggetarian": 2,
    "nonveg": 3,
}


def _effective_constraints(user: User | None, diet: str | None, exclude_allergens: list[str] | None):
    user_diet = user.diet if (user and user.diet) else None
    if user_diet and diet:
        # Allow narrowing (e.g. veg user browsing jain), never loosening.
        effective_diet = (
            diet
            if _DIET_STRICTNESS.get(diet, 99) < _DIET_STRICTNESS.get(user_diet, 99)
            else user_diet
        )
    else:
        effective_diet = user_diet or diet
    allergens = list(exclude_allergens or [])
    if user and user.allergens:
        allergens.extend(user.allergens)
    return effective_diet, allergens


@router.get(
    "/restaurants",
    response_model=Page[RestaurantOut],
    summary="List / search restaurants",
)
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    is_open: bool | None = None,
    q: str | None = Query(default=None, description="Name search"),
    diet: str | None = Query(default=None, pattern="^(veg|jain|eggetarian|nonveg)$"),
    max_price: int | None = Query(default=None, ge=0),
    max_eta: int | None = Query(default=None, ge=1, description="Max delivery ETA (minutes)"),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    sort: str = Query(default="rating_desc", pattern="^(rating_desc|rating_asc|name_asc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> dict:
    effective_diet, allergens = _effective_constraints(user, diet, None)
    user_city = user.city if user else None
    key = (
        "restaurants",
        city,
        cuisine,
        min_rating,
        is_open,
        q,
        effective_diet,
        max_price,
        max_eta,
        lat,
        lng,
        user_city,
        sort,
        page,
        page_size,
        tuple(sorted(allergens)),
    )

    def _produce() -> dict:
        items, total = catalog_service.list_restaurants(
            db,
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            is_open=is_open,
            q=q,
            diet=effective_diet,
            max_price=max_price,
            exclude_allergens=allergens,
            max_eta=max_eta,
            user_lat=lat,
            user_lng=lng,
            user_city=user_city,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        return _page([RestaurantOut.model_validate(r) for r in items], total, page, page_size)

    return _cached(key, _produce)


@router.get(
    "/restaurants/{restaurant_id}",
    response_model=RestaurantDetailOut,
    summary="Get a restaurant by id",
)
def get_restaurant(restaurant_id: str, db: Session = Depends(get_db)) -> RestaurantDetailOut:
    def _produce() -> RestaurantDetailOut:
        restaurant = catalog_service.get_restaurant(db, restaurant_id)
        if restaurant is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")
        dish_count = db.scalar(
            select(func.count()).select_from(Dish).where(Dish.restaurant_id == restaurant_id)
        ) or 0
        data = RestaurantDetailOut.model_validate(restaurant)
        data.dish_count = int(dish_count)
        return data

    return _cached(("restaurant_detail", restaurant_id), _produce)


@router.get(
    "/restaurants/{restaurant_id}/menu",
    response_model=Page[DishOut],
    summary="Get a restaurant's menu",
)
def get_menu(
    restaurant_id: str,
    diet: str | None = Query(default=None, pattern="^(veg|jain|eggetarian|nonveg)$"),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, ge=0),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    max_eta: int | None = Query(default=None, ge=1),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    sort: str = Query(default="name_asc", pattern="^(name_asc|price_asc|price_desc|rating_desc|eta_asc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=200),
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> dict:
    effective_diet, allergens = _effective_constraints(user, diet, None)
    user_city = user.city if user else None
    key = (
        "menu",
        restaurant_id,
        effective_diet,
        min_rating,
        max_price,
        spice_level,
        max_eta,
        lat,
        lng,
        user_city,
        sort,
        page,
        page_size,
        tuple(sorted(allergens)),
    )

    def _produce() -> dict:
        if catalog_service.get_restaurant(db, restaurant_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")
        items, total = catalog_service.get_menu(
            db,
            restaurant_id,
            diet=effective_diet,
            min_rating=min_rating,
            max_price=max_price,
            spice_level=spice_level,
            exclude_allergens=allergens,
            max_eta=max_eta,
            user_lat=lat,
            user_lng=lng,
            user_city=user_city,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        return _page([DishOut.model_validate(d) for d in items], total, page, page_size)

    return _cached(key, _produce)


@router.get("/dishes", response_model=Page[DishOut], summary="Search dishes")
def search_dishes(
    q: str | None = Query(default=None, description="Dish or restaurant name search"),
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = Query(default=None, pattern="^(veg|jain|eggetarian|nonveg)$"),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, ge=0),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: list[str] | None = Query(default=None),
    max_eta: int | None = Query(default=None, ge=1),
    is_open: bool | None = Query(default=None),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    sort: str = Query(
        default="rating_desc",
        pattern="^(rating_desc|price_asc|price_desc|name_asc|eta_asc)$",
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> dict:
    effective_diet, allergens = _effective_constraints(user, diet, exclude_allergens)
    user_city = user.city if user else None
    key = (
        "dishes",
        q,
        city,
        cuisine,
        effective_diet,
        min_rating,
        max_price,
        spice_level,
        max_eta,
        is_open,
        lat,
        lng,
        user_city,
        sort,
        page,
        page_size,
        tuple(sorted(allergens)),
    )

    def _produce() -> dict:
        items, total = catalog_service.search_dishes(
            db,
            q=q,
            city=city,
            cuisine=cuisine,
            diet=effective_diet,
            min_rating=min_rating,
            max_price=max_price,
            spice_level=spice_level,
            exclude_allergens=allergens,
            max_eta=max_eta,
            user_lat=lat,
            user_lng=lng,
            user_city=user_city,
            is_open=is_open,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        return _page([DishOut.model_validate(d) for d in items], total, page, page_size)

    return _cached(key, _produce)
