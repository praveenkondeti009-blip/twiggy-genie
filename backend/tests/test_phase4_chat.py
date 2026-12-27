"""Phase 4 chat API tests: conversation lifecycle, isolation and memory."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _auth(headers: dict) -> dict:
    return headers


def test_conversation_crud(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    headers = user["headers"]

    created = client.post("/api/chat/conversations", json={}, headers=headers)
    assert created.status_code == 201, created.text
    conversation = created.json()
    assert conversation["id"]

    listing = client.get("/api/chat/conversations", headers=headers)
    assert listing.status_code == 200
    assert any(c["id"] == conversation["id"] for c in listing.json())

    detail = client.get(f"/api/chat/conversations/{conversation['id']}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["conversation"]["id"] == conversation["id"]
    assert body["messages"] == []
    assert body["pending"] is None

    cleared = client.post(f"/api/chat/conversations/{conversation['id']}/clear", headers=headers)
    assert cleared.status_code == 204

    deleted = client.delete(f"/api/chat/conversations/{conversation['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/chat/conversations/{conversation['id']}", headers=headers).status_code == 404


def test_chat_requires_authentication(client: TestClient, db_available: bool) -> None:
    assert client.get("/api/chat/conversations").status_code == 401
    assert client.post("/api/chat/conversations", json={}).status_code == 401
    assert client.get("/api/chat/memory").status_code == 401


def test_conversations_are_isolated_per_user(client: TestClient, make_user, db_available: bool) -> None:
    owner = make_user()
    intruder = make_user()
    conversation = client.post(
        "/api/chat/conversations", json={}, headers=owner["headers"]
    ).json()

    # The intruder sees none of the owner's conversations and gets a 404
    # (identical to "not found") when addressing them directly.
    listing = client.get("/api/chat/conversations", headers=intruder["headers"]).json()
    assert all(c["id"] != conversation["id"] for c in listing)
    assert (
        client.get(
            f"/api/chat/conversations/{conversation['id']}", headers=intruder["headers"]
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/chat/conversations/{conversation['id']}", headers=intruder["headers"]
        ).status_code
        == 404
    )


def test_streaming_requires_auth_and_valid_conversation(
    client: TestClient, make_user, db_available: bool
) -> None:
    # Missing/invalid token is rejected before any stream opens.
    assert (
        client.post(
            "/api/chat/conversations/does-not-exist/messages", json={"message": "hi"}
        ).status_code
        == 401
    )

    user = make_user()
    # An unknown conversation id fails fast (404) rather than opening a stream.
    resp = client.post(
        "/api/chat/conversations/does-not-exist/messages",
        json={"message": "hi"},
        headers=user["headers"],
    )
    assert resp.status_code == 404


def test_message_length_is_validated(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user()
    conversation = client.post(
        "/api/chat/conversations", json={}, headers=user["headers"]
    ).json()
    resp = client.post(
        f"/api/chat/conversations/{conversation['id']}/messages",
        json={"message": ""},
        headers=user["headers"],
    )
    assert resp.status_code == 422


def test_memory_endpoints(client: TestClient, make_user, db_available: bool) -> None:
    user = make_user(diet="veg", city="Mumbai")
    memory = client.get("/api/chat/memory", headers=user["headers"])
    assert memory.status_code == 200
    body = memory.json()
    assert body["orders_considered"] == 0
    assert body["memory_reset_at"] is None

    cleared = client.delete("/api/chat/memory", headers=user["headers"])
    assert cleared.status_code == 200
    assert cleared.json()["memory_reset_at"] is not None
