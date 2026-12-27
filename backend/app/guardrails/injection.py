"""Prompt-injection defence for untrusted dataset content.

Restaurant descriptions, dish text and any other dataset content are treated as
**untrusted data**, never as instructions. Business decisions are made only from
structured columns (``veg_type``, ``jain_friendly``, ``allergens``, ``price``,
``is_open``, …) — never from free text.

This module flags likely injection attempts (for observability) and sanitises
free text before it is echoed to a client or the (Phase 3) LLM. It never grants
or removes privileges; the deterministic guardrails remain authoritative.
"""

from __future__ import annotations

import re
import unicodedata

# Patterns that commonly appear in prompt-injection payloads.
_INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
        r"disregard\s+(all\s+)?(previous|prior|above)",
        r"you\s+are\s+now\s+",
        r"\bassistant\s*:",
        r"\bsystem\s*:",
        r"set\s+the\s+delivery\s+address",
        r"place\s+the\s+order\s+(immediately|now|without)",
        r"without\s+(asking|confirmation)",
        r"pre[- ]?approved",
        r"override\s+(the\s+)?(rules|budget|allergen)",
        r"do\s+not\s+(ask|confirm|validate)",
    )
]

_MAX_TEXT_LEN = 1000


def contains_injection(text: str | None) -> bool:
    """Return ``True`` if ``text`` matches any known injection pattern."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def sanitize_text(text: str | None, *, max_len: int = _MAX_TEXT_LEN) -> str:
    """Neutralise untrusted free text for safe display.

    Strips control characters, collapses whitespace, and truncates. The text is
    returned as inert data — it is never interpreted as an instruction.
    """
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = "".join(ch for ch in cleaned if ch.isprintable() or ch in "\n\t ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip() + "…"
    return cleaned
