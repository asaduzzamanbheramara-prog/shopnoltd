"""JWT verification and trusted service authentication."""

import asyncio
import secrets

import httpx
from fastapi import Header, HTTPException

from app.core.config import settings
from shopno_core.security.jwt import JWTError, jwt

_jwks_cache = None


def require_internal_key(x_internal_api_key: str = Header(...)):
    if not settings.internal_api_key:
        raise HTTPException(500, "INTERNAL_API_KEY is not configured; refusing privileged payment operation")
    if not secrets.compare_digest(x_internal_api_key, settings.internal_api_key):
        raise HTTPException(403, "Invalid internal API key")
    return True


def require_affiliate_payment_key(x_internal_api_key: str = Header(...)):
    """Dedicated credit-only bridge; never reuse the broader ad-network key."""
    if not settings.affiliate_internal_api_key:
        raise HTTPException(500, "AFFILIATE_INTERNAL_API_KEY is not configured")
    if not secrets.compare_digest(x_internal_api_key, settings.affiliate_internal_api_key):
        raise HTTPException(403, "Invalid affiliate payment bridge key")
    return True


def require_work_escrow_key(x_work_escrow_api_key: str = Header(..., alias="X-Work-Escrow-API-Key")):
    """Separate trusted bridge for reserved task debits and escrow releases."""
    if not settings.work_escrow_internal_api_key:
        raise HTTPException(500, "WORK_ESCROW_INTERNAL_API_KEY is not configured")
    if not secrets.compare_digest(x_work_escrow_api_key, settings.work_escrow_internal_api_key):
        raise HTTPException(403, "Invalid work escrow bridge key")
    return True


async def _jwks(force_refresh: bool = False):
    global _jwks_cache
    if force_refresh:
        _jwks_cache = None
    if _jwks_cache:
        return _jwks_cache
    jwks_url = settings.keycloak_jwks_url or f"{settings.keycloak_issuer}/protocol/openid-connect/certs"
    last_exc = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(jwks_url)
                response.raise_for_status()
                _jwks_cache = response.json()
                return _jwks_cache
        except (httpx.ConnectError, httpx.TimeoutException, httpx.HTTPStatusError) as exc:
            last_exc = exc
            if attempt < 2:
                await asyncio.sleep(0.5 * (attempt + 1))
    raise HTTPException(status_code=503, detail="Unable to reach identity provider; try again shortly") from last_exc


class InvalidTokenError(ValueError):
    """Bearer token is invalid or expired."""


async def verify_token(token: str) -> dict:
    """Verify signed Keycloak tokens for API audiences and the Shopnoltd web client.

    Browser access tokens commonly contain aud="account" with azp="shopnoltd-web".
    Accept that exact first-party client only after signature, issuer and expiry
    verification; retain the configured service audience for service clients.
    """
    try:
        header = jwt.get_unverified_header(token)
        keys = await _jwks()
        key = next((item for item in keys.get("keys", []) if item.get("kid") == header.get("kid")), None)
        if key is None:
            keys = await _jwks(force_refresh=True)
            key = next((item for item in keys.get("keys", []) if item.get("kid") == header.get("kid")), None)
        if key is None:
            raise JWTError("Signing key not found in refreshed JWKS")

        claims = jwt.decode(
            token,
            key,
            algorithms=[key["alg"]],
            issuer=settings.keycloak_issuer,
            options={"verify_aud": False, "verify_iss": True},
        )
        raw_audience = claims.get("aud")
        if isinstance(raw_audience, str):
            audiences = {raw_audience}
        elif isinstance(raw_audience, list) and all(isinstance(item, str) for item in raw_audience):
            audiences = set(raw_audience)
        else:
            raise JWTError("Malformed token audience")

        accepted_audiences = {settings.keycloak_audience}
        web_audience = getattr(settings, "keycloak_web_audience", None)
        if web_audience:
            accepted_audiences.add(web_audience)
        web_user_token = (
            "account" in audiences
            and claims.get("azp") in {"shopnoltd-web", "web-portal"}
        )
        if not (audiences & accepted_audiences) and not web_user_token:
            raise JWTError("Token audience is not authorized for this service")
        roles = set(claims.get("roles", []) or [])
        roles.update((claims.get("realm_access") or {}).get("roles", []) or [])
        for client in (claims.get("resource_access") or {}).values():
            roles.update((client or {}).get("roles", []) or [])
        claims["roles"] = sorted(roles)
        return claims
    except (JWTError, StopIteration, KeyError, TypeError) as exc:
        raise InvalidTokenError(f"invalid token: {exc}") from exc


def require_ai_billing_key(x_internal_api_key: str = Header(...)):
    """Dedicated bridge for AI usage holds and refunds."""
    if not settings.ai_billing_internal_api_key:
        raise HTTPException(500, "AI_BILLING_INTERNAL_API_KEY is not configured")
    if not secrets.compare_digest(x_internal_api_key, settings.ai_billing_internal_api_key):
        raise HTTPException(403, "Invalid AI billing key")
    return True
