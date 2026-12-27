"""Gemini model factory and usage extraction (LangChain integration).

The model is configured entirely from the environment (``GEMINI_MODEL`` /
``GEMINI_API_KEY``). The key is read server-side only and is never returned to
a client, logged or embedded in a prompt.
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.ai.errors import AIError
from app.core.config import settings


def build_chat_model(
    *,
    model: str | None = None,
    tools: list | None = None,
    streaming: bool = False,
) -> BaseChatModel:
    """Build a configured Gemini chat model, optionally with tools bound.

    Raises :class:`AIError` (``not_configured``) when no key is present.
    """
    if not settings.google_api_key:
        raise AIError(
            "not_configured",
            "The AI assistant is not configured (no Gemini API key present).",
            retryable=False,
        )

    llm: BaseChatModel = ChatGoogleGenerativeAI(
        model=model or settings.gemini_model,
        google_api_key=settings.google_api_key,
        timeout=settings.gemini_timeout_seconds,
        # Retries are handled by the runtime so each attempt can be classified.
        max_retries=0,
        streaming=streaming,
    )
    if tools:
        llm = llm.bind_tools(tools)
    return llm


def usage_from_message(message: AIMessage) -> dict[str, int]:
    """Extract token usage from an ``AIMessage`` (0 when unavailable)."""
    usage = getattr(message, "usage_metadata", None) or {}
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    total = int(usage.get("total_tokens") or (input_tokens + output_tokens))
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total,
    }


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    """Return a monetary estimate from configurable per-1M-token rates."""
    rate_in = settings.gemini_cost_input_per_1m
    rate_out = settings.gemini_cost_output_per_1m
    if not rate_in and not rate_out:
        return 0.0
    return (input_tokens / 1_000_000) * rate_in + (output_tokens / 1_000_000) * rate_out
