import logging

import httpx
from fastapi import HTTPException, status
from shopno_core.security.jwt import JWTError, jwt

from app.core.config import settings

_jwks_cache = None
logger = logging.getLogger(__name__)


def realm_roles(payload: dict) -> set[str]:
    """Return verified realm roles only; client roles never grant platform admin."""
    roles = set(payload.get("realm_roles", []) or [])
    roles.update((payload.get("realm_access") or {}).get("roles", []) or [])
    if "realm_roles" not in payload:
        roles.update(payload.get("roles", []) or [])
    return roles


async def _jwks(force_refresh: bool = False):
    global _jwks_cache
    if force_refresh:
        _jwks_cache = None
    if _jwks_cache:
        return _jwks_cache
    async with httpx.AsyncClient() as c:
        jwks_url = settings.keycloak_jwks_url or f"{settings.keycloak_issuer}/protocol/openid-connect/certs"
        r = await c.get(jwks_url)
        r.raise_for_status()
        _jwks_cache = r.json()
    return _jwks_cache


async def verify_token(token: str) -> dict:
    try:
        h = jwt.get_unverified_header(token)
        unverified_claims = jwt.get_unverified_claims(token)
        keys = await _jwks()
        key = next((k for k in keys["keys"] if k["kid"] == h["kid"]), None)
        if key is None:
            keys = await _jwks(force_refresh=True)
            key = next((k for k in keys["keys"] if k["kid"] == h["kid"]), None)
        if key is None:
            raise JWTError("Signing key not found")
        # Keycloak browser clients may receive an access token with
        # aud="account" and azp identifying the first-party web client.
        # python-jose's audience validator expects a string and rejects a
        # standards-compliant aud array before it can validate membership.
        # Verify signature, issuer and expiry here, then enforce the accepted
        # audience set explicitly below.
        claims = jwt.decode(
            token,
            key,
            algorithms=[key["alg"]],
            audience=None,
            issuer=settings.keycloak_issuer,
            options={"verify_aud": False, "verify_iss": True},
        )
        raw_aud = claims.get("aud", [])
        if isinstance(raw_aud, str):
            token_audiences = {raw_aud}
        elif isinstance(raw_aud, list) and all(isinstance(item, str) for item in raw_aud):
            token_audiences = set(raw_aud)
        else:
            raise JWTError("malformed token audience")
        if settings.keycloak_audience not in token_audiences and not (
            "account" in token_audiences
            and claims.get("azp") in {"shopnoltd-web", "web-portal"}
        ):
            raise JWTError("token is not intended for this API")
        # Keep authoritative Keycloak realm roles separate from client roles.
        # Some API consumers need the combined list for ordinary permissions,
        # but tenant/platform administration must never be granted by a client role.
        realm_roles = set(claims.get("roles", []) or [])
        realm_roles.update((claims.get("realm_access") or {}).get("roles", []) or [])
        roles = set(realm_roles)
        for client in (claims.get("resource_access") or {}).values():
            roles.update((client or {}).get("roles", []) or [])
        claims["realm_roles"] = sorted(realm_roles)
        claims["roles"] = sorted(roles)
        return claims
    except Exception as e:
        claims = locals().get("unverified_claims") or {}
        logger.warning(
            "JWT validation failed category=%s kid=%s aud=%s iss=%s azp=%s exp=%s error=%s",
            type(e).__name__,
            (locals().get("h") or {}).get("kid"),
            claims.get("aud"),
            claims.get("iss"),
            claims.get("azp"),
            claims.get("exp"),
            e,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e


async def verify_token_admin(token: str) -> dict:
    u = await verify_token(token)
    if "admin" not in realm_roles(u):
        raise PermissionError("admin only")
    return u
