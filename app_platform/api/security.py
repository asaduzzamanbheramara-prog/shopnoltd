"""Fail-closed Keycloak JWT validation for the standalone Render API."""
import os
from functools import lru_cache
from typing import Any

import jwt
from fastapi import HTTPException
from jwt import PyJWKClient


ISSUER = os.getenv("KEYCLOAK_ISSUER", "https://auth.shopnoltd.dpdns.org/realms/shopnoltd").rstrip("/")
JWKS_URL = os.getenv("KEYCLOAK_JWKS_URL", f"{ISSUER}/protocol/openid-connect/certs")
AUDIENCE = os.getenv("KEYCLOAK_AUDIENCE", "api-service")


@lru_cache(maxsize=1)
def _jwks_client() -> PyJWKClient:
    if not ISSUER or not JWKS_URL or not AUDIENCE:
        raise RuntimeError("Keycloak authentication is not configured")
    return PyJWKClient(JWKS_URL, cache_jwk_set=True, lifespan=300, timeout=5)


def verify_admin_token(token: str) -> dict[str, Any]:
    """Verify signature, issuer, audience, expiry and realm-level admin role."""
    if not token:
        raise HTTPException(status_code=401, detail="Bearer token required",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        signing_key = _jwks_client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=None,
            issuer=ISSUER,
            options={
                "verify_aud": False,
                "require": ["exp", "iat", "sub", "iss", "aud"],
            },
        )
        raw_audiences = claims.get("aud", [])
        if isinstance(raw_audiences, str):
            audiences = {raw_audiences}
        elif isinstance(raw_audiences, list) and all(
            isinstance(item, str) for item in raw_audiences
        ):
            audiences = set(raw_audiences)
        else:
            raise jwt.InvalidAudienceError("Malformed token audience")

        # The portal's signed-in web client receives the standard Keycloak
        # "account" audience. Accept it only for the known first-party client;
        # all other callers must carry the configured API audience.
        first_party_web_token = (
            "account" in audiences
            and claims.get("azp") in {"shopnoltd-web", "web-portal"}
        )
        if AUDIENCE not in audiences and not first_party_web_token:
            raise jwt.InvalidAudienceError("Token audience is not authorized")
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Authentication provider is not configured") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token",
                            headers={"WWW-Authenticate": "Bearer"}) from exc
    except Exception as exc:
        # JWKS network failures must fail closed, never downgrade to anonymous access.
        raise HTTPException(status_code=503, detail="Identity provider signing keys unavailable") from exc

    realm_roles = set(claims.get("roles") or [])
    realm_roles.update((claims.get("realm_access") or {}).get("roles") or [])
    if not realm_roles.intersection({"platform_admin", "admin"}):
        raise HTTPException(status_code=403, detail="Administrator role required")
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise HTTPException(status_code=401, detail="Token subject is missing")
    return claims
