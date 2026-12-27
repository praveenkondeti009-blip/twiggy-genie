"""Phase 4 AI layer: Gemini integration, LangGraph agent and MCP client."""

from app.ai.errors import AIError, classify_gemini_error
from app.ai.llm import build_chat_model, usage_from_message
from app.ai.mcp_client import MCPToolExecutor, open_mcp_session
from app.ai.tools import AGENT_TOOL_SPECS, GATED_TOOLS

__all__ = [
    "AIError",
    "classify_gemini_error",
    "build_chat_model",
    "usage_from_message",
    "MCPToolExecutor",
    "open_mcp_session",
    "AGENT_TOOL_SPECS",
    "GATED_TOOLS",
]
