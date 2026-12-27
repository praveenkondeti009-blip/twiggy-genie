"""Ad-hoc live smoke test for the Phase 4 chat API (not part of the test suite).

Hits a locally running server at http://127.0.0.1:8000 and prints the SSE
event stream for a real agent turn. Never prints the bearer token or API keys.
"""

from __future__ import annotations

import json
import sys

import httpx

BASE = "http://127.0.0.1:8000"


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=120.0) as client:
        token_resp = client.post("/api/eval/token", json={"diet": "veg", "city": "Mumbai"})
        token_resp.raise_for_status()
        token = token_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        print(f"[1] eval token OK (len={len(token)})")

        conv_resp = client.post("/api/chat/conversations", json={}, headers=headers)
        conv_resp.raise_for_status()
        conversation_id = conv_resp.json()["id"]
        print(f"[2] conversation created id={conversation_id}")

        message = sys.argv[1] if len(sys.argv) > 1 else "Show me veg restaurants in Mumbai"
        print(f"[3] sending: {message!r}")
        with client.stream(
            "POST",
            f"/api/chat/conversations/{conversation_id}/messages",
            json={"message": message},
            headers=headers,
        ) as stream:
            event_name = None
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    event_name = line[len("event: ") :]
                elif line.startswith("data: "):
                    payload = json.loads(line[len("data: ") :])
                    summary = _summarize(event_name, payload)
                    print(f"    {event_name}: {summary}")

        detail = client.get(f"/api/chat/conversations/{conversation_id}", headers=headers)
        detail.raise_for_status()
        body = detail.json()
        print(f"[4] transcript messages={len(body['messages'])} pending={body['pending'] is not None}")
    return 0


def _summarize(event_name: str | None, payload: dict) -> str:
    if event_name == "text_delta":
        return repr(payload.get("text", ""))[:60]
    if event_name == "tool_started":
        return str(payload.get("name"))
    if event_name == "tool_completed":
        return f"{payload.get('name')} ok={payload.get('ok')} {payload.get('duration_ms')}ms"
    if event_name == "order_preview":
        preview = payload.get("preview", {})
        return f"restaurant={preview.get('restaurant_name')} total={preview.get('total_amount')}"
    if event_name == "confirmation_required":
        return f"pending_id={payload.get('pending_id')}"
    if event_name == "error":
        return f"code={payload.get('code')} msg={payload.get('message')}"
    return json.dumps(payload)[:80]


if __name__ == "__main__":
    raise SystemExit(main())
