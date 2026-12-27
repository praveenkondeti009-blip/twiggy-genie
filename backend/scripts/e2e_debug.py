"""In-process E2E debug: multi-turn order flow against the real MCP server."""

from __future__ import annotations

import asyncio
import json
import secrets
import traceback
import uuid

from app.services import agent_runtime, chat as chat_service
from app.db.session import SessionLocal
from app.models import User
from app.core.security import create_access_token, hash_password

BASE = "http://127.0.0.1:8000"


async def main() -> None:
    with SessionLocal() as db:
        user = User(
            email=f"e2e_{uuid.uuid4().hex}@e2e.local",
            password_hash=hash_password(secrets.token_urlsafe(24)),
            full_name="E2E User",
            city="Mumbai",
            diet="veg",
            budget=600,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id
        conv = chat_service.create_conversation(db, user, None)
        conv_id = conv.id
    token = create_access_token(subject=user_id)

    state: dict = {}

    async def emit(event: str, data: dict) -> None:
        if event == "text_delta":
            return
        print(f"  [{event}] {json.dumps(data, default=str)[:220]}")
        if event == "confirmation_required":
            state["pending_id"] = data.get("pending_id")

    script = [
        "I want a veg meal in Mumbai. Find a good restaurant and add one veg dish to my cart.",
        "Please show me the order preview so I can confirm.",
    ]

    try:
        for text in script:
            print(f"USER: {text}")
            state.pop("pending_id", None)
            result = await agent_runtime.run_turn(
                user_id=user_id, conversation_id=conv_id, token=token,
                user_text=text, emit=emit,
            )
            print(f"  -> {json.dumps(result, default=str)[:200]}")

        if state.get("pending_id"):
            print("USER: yes")
            result = await agent_runtime.confirm_pending(
                user_id=user_id, conversation_id=conv_id,
                pending_id=state["pending_id"], token=token, emit=emit,
            )
            print(f"  -> {json.dumps(result, default=str)[:200]}")
        else:
            print("!! no pending confirmation produced")
    except Exception:
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
