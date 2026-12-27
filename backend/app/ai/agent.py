"""LangGraph agent that drives conversational food ordering over MCP.

The graph is a classic tool-calling loop::

    START -> model -> (tools -> model)* -> END

* ``model`` streams the assistant's reply token-by-token (emitting ``text_delta``)
  and decides which tools to call.
* ``tools`` executes every requested tool through the real MCP client, emitting
  ``tool_started`` / ``tool_completed`` / ``cart_updated`` events.

Two safety properties are baked in:

1. ``place_order`` / ``approve_high_value_order`` are never bound to the model
   and are refused by the tool node (the deterministic execution gate).
2. The loop is hard-capped by ``settings.agent_max_iterations``.

Runtime dependencies (the LLM, the MCP executor and the event emitter) are
injected through the LangGraph ``configurable`` channel so the same compiled
graph can run against the live MCP server or deterministic test doubles.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.ai import events as ev
from app.ai.errors import AIError, classify_gemini_error
from app.ai.llm import estimate_cost_usd, usage_from_message
from app.ai.mcp_client import ToolResult
from app.ai.tools import GATED_TOOLS
from app.core.config import settings

# Tool output kept whole for the UI but trimmed before re-entering the prompt.
_MAX_TOOL_CONTEXT_CHARS = 6000


class AgentState(TypedDict, total=False):
    """Graph state."""

    messages: Annotated[list[BaseMessage], add_messages]
    iterations: int
    tool_events: list[dict[str, Any]]
    cart: dict[str, Any] | None
    preview: dict[str, Any] | None
    usage: dict[str, int]
    error: dict[str, Any] | None


def _deps(config: RunnableConfig) -> dict[str, Any]:
    return config.get("configurable", {})


def _truncate_for_model(payload: Any) -> str:
    """Serialise a tool result for the prompt, trimmed when very large."""
    try:
        text = json.dumps(payload, default=str, ensure_ascii=False)
    except (TypeError, ValueError):
        text = str(payload)
    if len(text) <= _MAX_TOOL_CONTEXT_CHARS:
        return text
    return text[:_MAX_TOOL_CONTEXT_CHARS] + "... (truncated)"


async def _stream_model(llm: Any, messages: list[BaseMessage], emit: Any) -> AIMessage:
    """Stream one model reply, retrying bounded, only when nothing was emitted.

    Retrying after partial text would duplicate the visible answer, so a
    retryable provider error is only retried while the stream is still empty.
    """
    attempts = max(settings.gemini_max_retries, 0) + 1
    last_error: AIError | None = None
    for attempt in range(attempts):
        accumulated: AIMessage | None = None
        emitted_any = False
        try:
            async for chunk in llm.astream(messages):
                accumulated = chunk if accumulated is None else accumulated + chunk
                text = getattr(chunk, "text", "") or ""
                if text:
                    emitted_any = True
                    await emit(ev.TEXT_DELTA, {"delta": text})
            return accumulated if accumulated is not None else AIMessage(content="")
        except Exception as exc:  # noqa: BLE001 - classified for the client
            last_error = classify_gemini_error(exc)
            if not last_error.retryable or emitted_any or attempt >= attempts - 1:
                raise
            await asyncio.sleep(0.5 * (attempt + 1))
    raise last_error or AIError("unknown", "The AI model is unavailable.")


async def model_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Stream the assistant reply and record tool calls / token usage."""
    deps = _deps(config)
    emit = deps["emit"]
    llm = deps["llm"]

    # Emit ``message_started`` once per turn, not once per model invocation.
    if state.get("iterations", 0) == 0:
        await emit(ev.MESSAGE_STARTED, {})

    try:
        accumulated = await _stream_model(llm, state["messages"], emit)
    except Exception as exc:  # noqa: BLE001 - classified for the client
        error = classify_gemini_error(exc)
        await emit(ev.ERROR, error.as_dict())
        return {
            "messages": [AIMessage(content="")],
            "iterations": state.get("iterations", 0) + 1,
            "error": error.as_dict(),
        }

    usage = usage_from_message(accumulated)
    prior = state.get("usage") or {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    total_usage = {
        "input_tokens": prior.get("input_tokens", 0) + usage["input_tokens"],
        "output_tokens": prior.get("output_tokens", 0) + usage["output_tokens"],
        "total_tokens": prior.get("total_tokens", 0) + usage["total_tokens"],
    }

    return {
        "messages": [accumulated],
        "iterations": state.get("iterations", 0) + 1,
        "usage": total_usage,
    }


async def tools_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Execute the requested tools through MCP, gating order placement."""
    deps = _deps(config)
    emit = deps["emit"]
    executor = deps["executor"]

    last = state["messages"][-1]
    tool_events = list(state.get("tool_events") or [])
    cart = state.get("cart")
    preview = state.get("preview")
    messages: list[BaseMessage] = []

    for call in getattr(last, "tool_calls", None) or []:
        name = call.get("name") or ""
        args = call.get("args") or {}
        call_id = call.get("id") or name

        if name in GATED_TOOLS:
            # Deterministic execution gate: order placement is never autonomous.
            result = ToolResult(
                ok=False,
                tool=name,
                error_code="requires_confirmation",
                error_message=(
                    "Order placement is handled by the confirmation step, not by you. "
                    "Ask the user to confirm the preview."
                ),
            )
            await emit(
                ev.TOOL_COMPLETED,
                {
                    "tool": name,
                    "ok": False,
                    "error_code": result.error_code,
                    "duration_ms": 0,
                    "blocked": True,
                },
            )
        else:
            await emit(ev.TOOL_STARTED, {"tool": name, "args": args})
            started = time.perf_counter()
            result = await executor.call(name, args)
            duration_ms = int((time.perf_counter() - started) * 1000)
            await emit(
                ev.TOOL_COMPLETED,
                {
                    "tool": name,
                    "ok": result.ok,
                    "duration_ms": duration_ms,
                    "error_code": result.error_code,
                },
            )

        summary = result.as_dict() if result.ok else {
            "tool": name,
            "ok": False,
            "error_code": result.error_code,
            "error_message": result.error_message,
        }
        messages.append(
            ToolMessage(
                content=_truncate_for_model(summary),
                tool_call_id=call_id,
                name=name or None,
            )
        )
        tool_events.append({**summary, "args": args})

        data = result.data if result.ok and isinstance(result.data, dict) else None
        if data is not None:
            if name in {"add_to_cart", "update_cart_item", "remove_from_cart", "clear_cart"}:
                cart = data.get("cart") or cart
                await emit(ev.CART_UPDATED, {"cart": cart})
            elif name == "view_cart":
                cart = data
                await emit(ev.CART_UPDATED, {"cart": cart})
            elif name == "preview_order":
                preview = data

    return {
        "messages": messages,
        "tool_events": tool_events,
        "cart": cart,
        "preview": preview,
    }


def _route_after_model(state: AgentState) -> str:
    last = state["messages"][-1]
    has_calls = bool(getattr(last, "tool_calls", None))
    if has_calls and state.get("iterations", 0) < settings.agent_max_iterations:
        return "tools"
    return "end"


def build_agent_graph():
    """Compile and return the agent graph (module-level singleton)."""
    graph = StateGraph(AgentState)
    graph.add_node("model", model_node)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges(
        "model", _route_after_model, {"tools": "tools", "end": END}
    )
    graph.add_edge("tools", "model")
    return graph.compile()


agent_graph = build_agent_graph()


def build_tool_specs() -> list:
    """Return the LangChain tool specs bound to the model."""
    from app.ai.tools import AGENT_TOOL_SPECS

    return list(AGENT_TOOL_SPECS)


__all__ = [
    "AgentState",
    "agent_graph",
    "build_agent_graph",
    "build_tool_specs",
    "model_node",
    "tools_node",
    "AIError",
    "estimate_cost_usd",
]
