"""Health endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.health import DatabaseHealth


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == app.title
    assert body["version"] == app.version
    assert "timestamp" in body

    # Database connectivity is reported as a boolean regardless of outcome.
    assert isinstance(body["database"]["connected"], bool)


def test_health_reports_connected_database(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.health.check_database_connection",
        lambda: (True, None),
    )
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"] == {"connected": True, "detail": None}


def test_health_reports_disconnected_database(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.health.check_database_connection",
        lambda: (False, "OperationalError: connection refused"),
    )
    response = client.get("/api/health")
    assert response.status_code == 200

    database = response.json()["database"]
    assert database["connected"] is False
    assert "connection refused" in database["detail"]


def test_database_health_schema() -> None:
    health = DatabaseHealth(connected=False, detail=None)
    assert health.connected is False
    assert health.detail is None


def test_root_metadata(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == app.title
    assert body["health"] == "/api/health"


def test_docs_available(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/api/health" in response.json()["paths"]
