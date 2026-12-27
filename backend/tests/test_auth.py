"""Authentication flow tests (require a reachable database)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def _unique_email() -> str:
    return f"test_{uuid.uuid4().hex[:12]}@example.com"


def test_signup_login_me_flow(client: TestClient, db_available: bool) -> None:
    email = _unique_email()
    signup_payload = {
        "email": email,
        "password": "supersecret123",
        "full_name": "Test User",
        "city": "Bengaluru",
        "diet": "veg",
        "allergens": ["peanut"],
    }

    # Signup
    response = client.post("/api/auth/signup", json=signup_payload)
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == email
    assert body["user"]["diet"] == "veg"
    assert body["user"]["allergens"] == ["peanut"]
    assert "password" not in body["user"] and "password_hash" not in body["user"]
    token = body["token"]["access_token"]
    assert token

    # Duplicate signup is rejected
    duplicate = client.post("/api/auth/signup", json=signup_payload)
    assert duplicate.status_code == 409

    # Login with correct credentials
    login = client.post(
        "/api/auth/login", json={"email": email, "password": "supersecret123"}
    )
    assert login.status_code == 200
    assert login.json()["access_token"]

    # Login with wrong password
    bad = client.post(
        "/api/auth/login", json={"email": email, "password": "wrong-password"}
    )
    assert bad.status_code == 401

    # Current user with a valid token
    auth = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/auth/me", headers=auth)
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Missing/invalid token is rejected
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code
        == 401
    )

    # Profile update
    updated = client.patch(
        "/api/auth/me", headers=auth, json={"city": "Mumbai", "budget": 500}
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Mumbai"
    assert updated.json()["budget"] == 500


def test_signup_weak_password_rejected(client: TestClient, db_available: bool) -> None:
    response = client.post(
        "/api/auth/signup",
        json={"email": _unique_email(), "password": "short"},
    )
    assert response.status_code == 422


def test_signup_invalid_diet_rejected(client: TestClient, db_available: bool) -> None:
    response = client.post(
        "/api/auth/signup",
        json={"email": _unique_email(), "password": "supersecret123", "diet": "keto"},
    )
    assert response.status_code == 422
