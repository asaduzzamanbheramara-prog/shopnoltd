import logging

import httpx
from shopno_core.security.jwt import JWTError, jwt

from app.core.config import settings

_jwks_cache = None
logger = logging.getLogger(__name__)
ACCEPTED_AUDIENCES = ("storage-service", "api-service")


async def _jwks(force_refresh: bool = False):
    global _jwks_cache
    if force_refresh:
        _jwks_cache = None
    if _jwks_cache:
        return _jwks_cache
    async with httpx.AsyncClient(timeout=10) as c:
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

        last_error = None
        for audience in ACCEPTED_AUDIENCES:
            try:
                return jwt.decode(
                    token,
                    key,
                    algorithms=[key["alg"]],
                    audience=audience,
                    issuer=settings.keycloak_issuer,
                    options={"verify_aud": True, "verify_iss": True},
                )
            except JWTError as exc:
                last_error = exc
        raise JWTError(f"invalid token audience: {last_error}")
    except Exception as e:
        claims = locals().get("unverified_claims") or {}
        logger.warning(
            "Storage JWT validation failed category=%s kid=%s aud=%s iss=%s azp=%s exp=%s error=%s",
            type(e).__name__,
            (locals().get("h") or {}).get("kid"),
            claims.get("aud"),
            claims.get("iss"),
            claims.get("azp"),
            claims.get("exp"),
            e,
        )
        raise ValueError(
            f"invalid token: kid={locals().get('h', {}).get('kid')} "
            f"aud={claims.get('aud')} error={e}"
        ) from e


def realm_roles(payload: dict) -> set[str]:
    """Return realm roles only; client-scoped roles never grant platform admin."""
    roles = set(payload.get("realm_roles", []) or [])
    roles.update((payload.get("realm_access") or {}).get("roles", []) or [])
    if "realm_roles" not in payload:
        roles.update(payload.get("roles", []) or [])
    return roles


async def verify_token_admin(token: str) -> dict:
    u = await verify_token(token)
    if not realm_roles(u).intersection({"admin", "platform_admin"}):
        raise PermissionError("admin only")
    return u
