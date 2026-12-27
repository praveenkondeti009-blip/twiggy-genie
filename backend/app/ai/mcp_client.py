"""Real MCP client over Streamable HTTP.

The agent talks to the Phase 3 MCP server through the *official* MCP client SDK
(``streamable_http_client`` + ``ClientSession``) authenticating with the signed-in
user's bearer token. Nothing here bypasses the MCP surface: every catalog read
and every cart/order mutation flows through MCP tools, so all server-side
guardrails apply unchanged.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Protocol

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import settings


@asynccontextmanager
async def open_mcp_session(url: str, token: str) -> AsyncIterator[ClientSession]:
    """Open an authenticated Streamable HTTP MCP session."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    timeout = httpx2.Timeout(connect=10.0, read=None, write=30.0, pool=10.0)
    async with httpx2.AsyncClient(headers=headers, timeout=timeout) as http:
        async with streamable_http_client(url, http_client=http) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session


@dataclass(slots=True)
class ToolResult:
    """Normalised result of one MCP tool call."""

    ok: bool
    data: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    raw_text: str = ""
    tool: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "ok": self.ok,
            "data": self.data,
            "error_code": self.error_code,
            "error_message": self.error_message,
        }


class ToolExecutor(Protocol):
    """Minimal contract the agent depends on (real MCP or a test double)."""

    async def list_tools(self) -> list[dict[str, Any]]: ...

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult: ...


def _extract_error(text: str) -> tuple[str, str]:
    """Parse the ``{"code","message"}`` payload from a tool error string."""
    start = text.find("{")
    if start != -1:
        try:
            payload = json.loads(text[start:])
            return str(payload.get("code", "tool_error")), str(payload.get("message", text))
        except (ValueError, TypeError):
            pass
    return "tool_error", text.strip() or "The tool could not complete the request."


def _text_of(result: Any) -> str:
    return "".join(getattr(part, "text", "") or "" for part in (result.content or []))


class MCPToolExecutor:
    """Executes tools through a live MCP :class:`ClientSession`."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._tool_cache: list[dict[str, Any]] | None = None

    async def list_tools(self) -> list[dict[str, Any]]:
        if self._tool_cache is None:
            listing = await self._session.list_tools()
            self._tool_cache = [
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "input_schema": getattr(tool, "input_schema", None) or {},
                }
                for tool in listing.tools
            ]
        return self._tool_cache

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        """Call one MCP tool and normalise the outcome (never raises)."""
        try:
            result = await self._session.call_tool(name, arguments or {})
        except Exception as exc:  # noqa: BLE001 - network/protocol failure
            return ToolResult(
                ok=False,
                tool=name,
                error_code="tool_error",
                error_message=f"The tool could not be reached ({type(exc).__name__}).",
            )

        text = _text_of(result)
        if getattr(result, "is_error", False):
            code, message = _extract_error(text)
            return ToolResult(
                ok=False, tool=name, error_code=code, error_message=message, raw_text=text
            )

        structured = getattr(result, "structured_content", None)
        if structured is None and text:
            start = text.find("{")
            if start != -1:
                try:
                    structured = json.loads(text[start:])
                except (ValueError, TypeError):
                    structured = None
        data = structured if isinstance(structured, dict) else {"value": structured}
        return ToolResult(ok=True, tool=name, data=data, raw_text=text)


@dataclass(slots=True)
class RecordingExecutor:
    """In-memory executor used by deterministic unit tests (no MCP/network)."""

    tools: list[dict[str, Any]] = field(default_factory=list)
    responses: dict[str, ToolResult] = field(default_factory=dict)
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    async def list_tools(self) -> list[dict[str, Any]]:
        return self.tools

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        self.calls.append((name, arguments))
        result = self.responses.get(
            name,
            ToolResult(
                ok=False, tool=name, error_code="tool_error", error_message="no canned response"
            ),
        )
        result.tool = name
        return result


def mcp_server_url() -> str:
    """Return the MCP endpoint URL the in-process agent should connect to."""
    return f"{settings.mcp_base_url.rstrip('/')}{settings.mcp_streamable_path}"
