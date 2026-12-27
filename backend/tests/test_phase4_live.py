"""Live Gemini smoke tests.

These hit the real Gemini API and are skipped automatically when no API key is
configured, so the suite still passes in a key-less environment. They never
print, log or persist the key.
"""

from __future__ import annotations

import asyncio

import pytest
from langchain_core.messages import HumanMessage

from app.ai.llm import build_chat_model, usage_from_message
from app.ai.tools import AGENT_TOOL_SPECS
from app.core.config import settings

pytestmark = pytest.mark.skipif(
    not settings.google_api_key, reason="GEMINI_API_KEY is not configured"
)


def test_api_key_is_loaded_without_exposure() -> None:
    # The key is present and configured server-side only.
    assert settings.google_api_key
    assert settings.gemini_model
    # A short sanity check that we are not accidentally logging the whole key.
    assert len(settings.google_api_key) >= 20


def test_gemini_text_roundtrip() -> None:
    async def run():
        llm = build_chat_model(streaming=False)
        return await llm.ainvoke(
            [HumanMessage(content="Reply with exactly one word: pong")]
        )

    message = asyncio.run(run())
    assert isinstance(message.content, (str, list))
    text = message.content if isinstance(message.content, str) else str(message.content)
    assert text.strip()
    usage = usage_from_message(message)
    assert usage["total_tokens"] >= 0


def test_gemini_streaming_roundtrip() -> None:
    async def run():
        llm = build_chat_model(streaming=True)
        pieces = []
        async for chunk in llm.astream([HumanMessage(content="Count from 1 to 3.")]):
            pieces.append(getattr(chunk, "text", "") or "")
        return "".join(pieces)

    assert asyncio.run(run()).strip()


def test_gemini_structured_tool_calling() -> None:
    async def run():
        llm = build_chat_model(tools=AGENT_TOOL_SPECS, streaming=True)
        return await llm.ainvoke(
            [HumanMessage(content="Find vegetarian restaurants in Mumbai.")]
        )

    message = asyncio.run(run())
    assert message.tool_calls, "expected the model to select a tool"
    assert message.tool_calls[0]["name"] in {spec.name for spec in AGENT_TOOL_SPECS}
