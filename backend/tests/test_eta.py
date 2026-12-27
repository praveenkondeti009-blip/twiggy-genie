"""Deterministic delivery-ETA tests."""

from __future__ import annotations

from app.services.eta import (
    CITY_CENTROIDS,
    estimate_eta_minutes,
    eta_for_cart,
    haversine_km,
    resolve_user_location,
)

BENGALURU = CITY_CENTROIDS["bengaluru"]


def test_haversine_zero_for_same_point() -> None:
    assert haversine_km(12.97, 77.59, 12.97, 77.59) == 0


def test_haversine_known_distance() -> None:
    # Bengaluru <-> Chennai is roughly 290 km.
    distance = haversine_km(12.9716, 77.5946, 13.0827, 80.2707)
    assert 250 < distance < 320


def test_eta_formula_zero_distance() -> None:
    # Same location -> travel 0, so ETA = prep + handling buffer (5).
    eta = estimate_eta_minutes(
        10, BENGALURU[0], BENGALURU[1], user_lat=BENGALURU[0], user_lng=BENGALURU[1]
    )
    assert eta == 15


def test_eta_increases_with_distance() -> None:
    near = estimate_eta_minutes(
        10, BENGALURU[0], BENGALURU[1], user_lat=BENGALURU[0] + 0.01, user_lng=BENGALURU[1]
    )
    far = estimate_eta_minutes(
        10, BENGALURU[0], BENGALURU[1], user_lat=BENGALURU[0] + 0.5, user_lng=BENGALURU[1]
    )
    assert far > near


def test_city_centroid_fallback() -> None:
    lat, lng, source = resolve_user_location(None, None, "Pune")
    assert source == "city_centroid"
    assert (lat, lng) == CITY_CENTROIDS["pune"]


def test_default_and_coordinate_sources() -> None:
    assert resolve_user_location(None, None, None)[2] == "default"
    assert resolve_user_location(1.0, 2.0, "Pune")[2] == "coordinates"


def test_eta_for_cart_uses_max_prep() -> None:
    cart_eta = eta_for_cart(
        [10, 30, 20], BENGALURU[0], BENGALURU[1], user_lat=BENGALURU[0], user_lng=BENGALURU[1]
    )
    # max prep is 30 -> 30 + 5 buffer = 35
    assert cart_eta == 35


def test_cross_city_eta_without_coordinates_is_none() -> None:
    eta = estimate_eta_minutes(
        15,
        BENGALURU[0],
        BENGALURU[1],
        user_city="Hyderabad",
        restaurant_city="Bengaluru",
    )
    assert eta is None
    # Same city computes normally
    same = estimate_eta_minutes(
        15,
        BENGALURU[0],
        BENGALURU[1],
        user_city="Bengaluru",
        restaurant_city="Bengaluru",
    )
    assert same is not None and 15 <= same < 120
