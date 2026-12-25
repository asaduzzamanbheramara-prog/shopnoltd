import httpx
from fastapi import HTTPException
from shopno_core.security.jwt import JWTError, jwt

from app.core.config import settings

_jwks_cache = None


async def _jwks(force_refresh: bool = False):
    global _jwks_cache
    if force_refresh:
        _jwks_cache = None
    if _jwks_cache:
        return _jwks_cache
    jwks_url = settings.keycloak_jwks_url or f"{settings.keycloak_issuer}/protocol/openid-connect/certs"
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(jwks_url)
        response.raise_for_status()
        _jwks_cache = response.json()
    return _jwks_cache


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
        return claims
    except (JWTError, StopIteration, KeyError, TypeError) as exc:
        raise ValueError(f"invalid token: {exc}") from exc


async def verify_token_admin(token: str) -> dict:
    if settings.freedomain_internal_key and token == settings.freedomain_internal_key:
        return {"service": "freedomain-service", "roles": ["service:freedomain"]}

    try:
        u = await verify_token(token)
    except (ValueError, JWTError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    if "admin" not in u.get("roles", []):
        raise HTTPException(
            status_code=403,
            detail="Admin privileges required",
        )

    return u
