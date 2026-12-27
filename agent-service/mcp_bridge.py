"""Read-only MCP surface for the authenticated Shopno Agent.

The bridge is hard-disabled until Keycloak issues tokens with a dedicated
MCP audience and scope. It never accepts the Agent UI's api-service token,
browser cookies, or shared service credentials.
"""
from __future__ import annotations

import os
from typing import Any

from jose import JWTError, jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import AnyHttpUrl

import main as agent

ISSUER = os.environ.get("KEYCLOAK_ISSUER", agent.ISSUER).rstrip("/")
AUDIENCE = os.environ.get("MCP_AUDIENCE", "").strip()
REQUIRED_SCOPE = os.environ.get("MCP_REQUIRED_SCOPE", "shopno-agent:read").strip()
# Comma-separated Keycloak client IDs permitted to obtain MCP tokens. Empty means deny all.
ALLOWED_CLIENT_IDS = frozenset(
    item.strip() for item in os.environ.get("MCP_ALLOWED_CLIENT_IDS", "").split(",") if item.strip()
)
RESOURCE_URL = os.environ.get(
    "MCP_RESOURCE_URL", "https://agent.shopnoltd.dpdns.org/mcp"
).rstrip("/")
ALLOWED_HOST = os.environ.get("MCP_ALLOWED_HOST", "agent.shopnoltd.dpdns.org").strip()


class KeycloakMCPTokenVerifier(TokenVerifier):
    """Validate a dedicated Keycloak audience and narrow read-only scope."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not AUDIENCE or not REQUIRED_SCOPE or not ALLOWED_CLIENT_IDS or not token:
            return None
        try:
            header = jwt.get_unverified_header(token)
            jwks = await agent._jwks()
            key = next(
                (item for item in jwks.get("keys", []) if item.get("kid") == header.get("kid")),
                None,
            )
            if key is None:
                jwks = await agent._jwks(force=True)
                key = next(
                    (item for item in jwks.get("keys", []) if item.get("kid") == header.get("kid")),
                    None,
                )
            if key is None:
                return None
            claims = jwt.decode(
                token,
                key,
                algorithms=[key.get("alg", "RS256")],
                audience=AUDIENCE,
                issuer=ISSUER,
                options={"require_exp": True, "require_sub": True},
            )
            # Keycloak sets azp to the OAuth client that obtained this token.
            # Require an explicit allowlist so browser clients cannot reuse MCP audience/scope.
            authorized_party = claims.get("azp")
            if not isinstance(authorized_party, str) or authorized_party not in ALLOWED_CLIENT_IDS:
                return None
            raw_scopes = claims.get("scope", "")
            # OAuth scope claims must be a space-delimited string; reject
            # arrays, objects, nulls, and other malformed token payloads.
            if not isinstance(raw_scopes, str):
                return None
            scopes = raw_scopes.split()
            if REQUIRED_SCOPE not in scopes:
                return None
            subject = claims.get("sub")
            if not isinstance(subject, str):
                return None
            if not agent.USER_RE.fullmatch(subject):
                return None
            return AccessToken(
                token=token,
                client_id=authorized_party,
                scopes=scopes,
                expires_at=int(claims["exp"]),
                subject=subject,
                claims=claims,
            )
        except (JWTError, KeyError, TypeError, ValueError):
            return None


def session_status(subject: str) -> dict[str, Any]:
    """Return only the authenticated caller's own coarse-grained Agent state."""
    sink = agent.sinks.get(subject)
    return {
        "authenticated": True,
        "active_task": subject in agent.running,
        "task_status": getattr(sink, "status", "idle"),
        "browser_extension_connected": subject in agent.extensions,
        "isolated_browser_session": subject in agent.browser_sessions,
        "last_task_finished_at": getattr(sink, "finished_at", None),
    }


mcp = FastMCP(
    "Shopno Agent",
    instructions=(
        "Read-only access to the authenticated caller's own Shopno Agent session. "
        "Never request credentials, tokens, cookies, or secrets."
    ),
    token_verifier=KeycloakMCPTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl(ISSUER),
        resource_server_url=AnyHttpUrl(RESOURCE_URL),
        required_scopes=[REQUIRED_SCOPE],
        # Keycloak uses a dedicated audience identifier, checked by our verifier.
        validate_token_resource=False,
    ),
    # MCP SDK 1.30.0 configures transport options on FastMCP itself;
    # streamable_http_app() is a no-argument factory in the 1.x line.
    host="0.0.0.0",
    streamable_http_path="/",
    json_response=True,
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=[ALLOWED_HOST, f"{ALLOWED_HOST}:*"],
        allowed_origins=["https://shopnoltd.dpdns.org"],
    ),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False))
def shopno_agent_session_status() -> dict[str, Any]:
    """Get the current authenticated user's own task and browser connection status."""
    access = get_access_token()
    if access is None or not access.subject:
        return {"authenticated": False, "error": "A valid Shopno Agent MCP session is required."}
    return session_status(access.subject)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False))
def shopno_agent_service_health() -> dict[str, str]:
    """Check Shopno Agent service health; returns no private user data."""
    return {"service": "Shopno Agent", "status": "ok"}


mcp_app = mcp.streamable_http_app()
