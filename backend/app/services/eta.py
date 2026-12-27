"""Deterministic delivery-ETA calculation.

    ETA = dish preparation time + distance-based travel time + handling buffer

The dish preparation time for an order is the **maximum** ``prep_minutes`` of
its dishes (items cook in parallel). Travel time uses the great-circle
(haversine) distance between the restaurant and the delivery location, divided
by an assumed average speed.

Assumptions / fallbacks (documented for reviewers):

* Assumed average travel speed: ``settings.eta_travel_speed_kmh`` (25 km/h),
  which blends city-traffic two-wheeler speeds.
* If the user supplies coordinates (``lat``/``lng``), those are used.
* Otherwise the delivery location falls back to the **city centroid** of the
  user's ``city`` (``CITY_CENTROIDS`` below).
* If no location can be resolved at all, a default distance
  (``settings.eta_default_distance_km``, 4 km) is assumed.
"""

from __future__ import annotations

import math

from app.core.config import settings

# Approximate city-centre coordinates for the six dataset cities.
CITY_CENTROIDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

_EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two points, in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def resolve_user_location(
    user_lat: float | None,
    user_lng: float | None,
    user_city: str | None,
) -> tuple[float, float, str]:
    """Return ``(lat, lng, source)`` for the delivery location, applying fallbacks."""
    if user_lat is not None and user_lng is not None:
        return float(user_lat), float(user_lng), "coordinates"
    if user_city:
        centroid = CITY_CENTROIDS.get(user_city.strip().lower())
        if centroid is not None:
            return centroid[0], centroid[1], "city_centroid"
    return 0.0, 0.0, "default"


def is_same_city(user_city: str | None, restaurant_city: str | None) -> bool:
    """Return True when both cities are missing or match case-insensitively."""
    if not user_city or not restaurant_city:
        return True
    return user_city.strip().lower() == restaurant_city.strip().lower()


def estimate_eta_minutes(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    restaurant_city: str | None = None,
) -> int | None:
    """Return the integer delivery-ETA estimate (minutes) for one order/dish.

    When no explicit coordinates are provided and ``user_city`` does not match
    ``restaurant_city``, returns ``None`` rather than computing an unrealistic
    inter-city scooter ride.
    """
    if user_lat is None or user_lng is None:
        if not is_same_city(user_city, restaurant_city):
            return None
    dest_lat, dest_lng, source = resolve_user_location(user_lat, user_lng, user_city)
    if source == "default":
        distance_km = settings.eta_default_distance_km
    else:
        distance_km = haversine_km(restaurant_lat, restaurant_lng, dest_lat, dest_lng)

    travel_minutes = distance_km / max(settings.eta_travel_speed_kmh, 0.1) * 60
    total = (
        max(int(prep_minutes), 0)
        + math.ceil(travel_minutes)
        + settings.eta_handling_buffer_minutes
    )
    return max(total, 1)


def eta_for_cart(
    prep_minutes: list[int],
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    restaurant_city: str | None = None,
) -> int | None:
    """ETA for a multi-item cart: max prep time across dishes + travel."""
    prep = max(prep_minutes) if prep_minutes else 0
    return estimate_eta_minutes(
        prep,
        restaurant_lat,
        restaurant_lng,
        user_lat,
        user_lng,
        user_city,
        restaurant_city=restaurant_city,
    )
