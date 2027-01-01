"""Fail-closed internal OAuth membership lookup for mailbox ownership."""
import re

import httpx

from app.core.config import settings


class MembershipLookupError(RuntimeError):
    pass


async def lookup_active_membership(keycloak_id: str) -> dict:
    base = settings.oauth_service_url.strip().rstrip("/")
    key = settings.oauth_service_internal_key.strip()
    if not base or not key or key in {"CHANGE_ME", "CHANGE_ME_INTERNAL_KEY"}:
        raise MembershipLookupError("membership lookup is not configured")
    # The subject is embedded in a URL path; accept only a conservative
    # path-safe alphabet and reject separators, query/fragment delimiters,
    # whitespace and control characters.
    if not isinstance(keycloak_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}", keycloak_id):
        raise MembershipLookupError("invalid identity")
    try:
        timeout = httpx.Timeout(connect=2.0, read=4.0, write=2.0, pool=2.0)
        async with httpx.AsyncClient(
            timeout=timeout, trust_env=False, follow_redirects=False
        ) as client:
            response = await client.get(
                f"{base}/api/v1/users/internal/{keycloak_id}/mailbox-membership",
                headers={"X-Account-Provisioning-Key": key},
            )
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise MembershipLookupError("membership lookup failed") from exc
    if (
        not isinstance(data, dict)
        or data.get("keycloak_id") != keycloak_id
        or not data.get("tenant_id")
        or data.get("active") is not True
    ):
        raise MembershipLookupError("membership response is invalid")
    return data
