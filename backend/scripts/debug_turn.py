"""In-process debug runner for one agent turn (prints full traceback)."""

from __future__ import annotations

import asyncio
import traceback

import httpx

from app.services import agent_runtime, chat as chat_service
from app.db.session import SessionLocal
from app.models import User


async def main() -> None:
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=30.0) as client:
        token = client.post("/api/eval/token", json={"diet": "veg", "city": "Mumbai"}).json()["token"]

    from app.core.security import decode_access_token

    payload = decode_access_token(token)
    user_id = int(payload["sub"])

    with SessionLocal() as db:
        user = db.get(User, user_id)
        conversation = chat_service.create_conversation(db, user, None)
        conversation_id = conversation.id

    async def emit(event: str, data: dict) -> None:
        print(f"  {event}: {str(data)[:160]}")

    try:
        result = await agent_runtime.run_turn(
            user_id=user_id,
            conversation_id=conversation_id,
            token=token,
            user_text="Show me veg restaurants in Mumbai",
            emit=emit,
        )
        print("RESULT:", result)
    except Exception:
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
