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
    try:
        h = jwt.get_unverified_header(token)
        keys = await _jwks()
        key = next((k for k in keys.get("keys", []) if k.get("kid") == h.get("kid")), None)
        if key is None:
            keys = await _jwks(force_refresh=True)
            key = next((k for k in keys.get("keys", []) if k.get("kid") == h.get("kid")), None)
        if key is None:
            raise JWTError("Signing key not found in refreshed JWKS")
        return jwt.decode(
            token,
            key,
            algorithms=[key["alg"]],
            audience=settings.keycloak_audience,
            options={"verify_aud": True},
        )
    except (JWTError, StopIteration) as e:
        raise ValueError(f"invalid token: {e}") from e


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
