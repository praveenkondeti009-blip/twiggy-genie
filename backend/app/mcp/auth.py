"""Bearer-token verification for the MCP server.

The MCP transport authenticates every request with a bearer token. We validate
the exact same JWT that protects the REST API (see ``app.core.security``) and
resolve the user identity from its ``sub`` claim. The verified user id is then
carried on the MCP ``AccessToken.subject`` so tools can enforce strict
per-user isolation.
"""

from __future__ import annotations

from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.core.security import decode_access_token
from app.db.session import SessionLocal
from app.models import User


class JWTTokenVerifier(TokenVerifier):
    """Verify Twiggy Genie JWTs and resolve the owning user id."""

    async def verify_token(self, token: str) -> AccessToken | None:
        """Return an :class:`AccessToken` for a valid JWT, else ``None``.

        Any decoding error, missing subject, or unknown user is treated as an
        authentication failure. No internal detail is surfaced to the client.
        """
        if not token:
            return None
        try:
            payload = decode_access_token(token)
        except Exception:  # noqa: BLE001 - any JWT error is an auth failure
            return None

        subject = payload.get("sub")
        if subject is None:
            return None
        try:
            user_id = int(subject)
        except (TypeError, ValueError):
            return None

        # Confirm the user still exists before trusting the identity.
        with SessionLocal() as db:
            if db.get(User, user_id) is None:
                return None

        expires_at = payload.get("exp")
        return AccessToken(
            token=token,
            client_id=str(user_id),
            scopes=[],
            subject=str(user_id),
            expires_at=int(expires_at) if isinstance(expires_at, (int, float)) else None,
            claims={"iss": "twiggy-genie"},
        )
