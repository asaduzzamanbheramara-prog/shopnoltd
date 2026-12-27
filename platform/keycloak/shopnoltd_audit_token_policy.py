"""Fail-closed claim checks for the Shopnoltd Keycloak readiness audit.

This validates claims in the access token returned directly by Keycloak through
the runner's localhost-only port-forward. It is not JWT signature verification;
operators must separately review effective Keycloak role mappings.
"""
import base64
import json
import time


APPROVED_REALM_MANAGEMENT_ROLES = frozenset({"view-users", "query-users", "view-realm"})
PROHIBITED_BUILTIN_ROLES = frozenset({
    "admin",
    "administrator",
    "realm-admin",
    "manage-realm",
    "manage-users",
    "manage-clients",
    "manage-identity-providers",
    "manage-events",
    "impersonation",
    "create-client",
    "manage-authorization",
    "manage-roles",
})


def verify_audit_token_claims(access_token, expected_client_id, expected_issuer, now=None):
    """Return the verified realm-management role names or fail closed."""
    if not isinstance(access_token, str):
        raise RuntimeError("Keycloak returned a token with an unexpected format")
    parts = access_token.split(".")
    if len(parts) != 3:
        raise RuntimeError("Keycloak returned a token with an unexpected format")
    try:
        payload_segment = parts[1]
        payload_segment += "=" * (-len(payload_segment) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload_segment.encode("ascii")))
    except Exception:
        raise RuntimeError("Could not decode Keycloak access-token claims") from None
    if not isinstance(claims, dict):
        raise RuntimeError("Keycloak access-token claims are not an object")

    if not isinstance(expected_issuer, str) or not expected_issuer.startswith('https://'):
        raise RuntimeError("Expected Keycloak issuer must be an HTTPS canonical issuer URL")
    if claims.get("iss") != expected_issuer:
        raise RuntimeError("Audit token issuer does not match the configured Keycloak realm")
    if claims.get("azp") != expected_client_id:
        raise RuntimeError("Audit token was not issued to the dedicated audit client")
    try:
        expiry = int(claims.get("exp", 0))
    except (TypeError, ValueError):
        raise RuntimeError("Audit token expiry claim is invalid") from None
    if expiry <= int(time.time() if now is None else now):
        raise RuntimeError("Audit token is expired or has no valid expiry")

    resources = claims.get("resource_access")
    realm_management = resources.get("realm-management") if isinstance(resources, dict) else None
    actual_roles = realm_management.get("roles") if isinstance(realm_management, dict) else None
    if (
        not isinstance(actual_roles, list)
        or any(not isinstance(role, str) for role in actual_roles)
        or set(actual_roles) != APPROVED_REALM_MANAGEMENT_ROLES
        or len(actual_roles) != len(APPROVED_REALM_MANAGEMENT_ROLES)
    ):
        raise RuntimeError("Audit token realm-management roles do not exactly match the approved read-only set")

    observed_roles = set()
    realm_access = claims.get("realm_access")
    if isinstance(realm_access, dict) and isinstance(realm_access.get("roles"), list):
        observed_roles.update(role for role in realm_access["roles"] if isinstance(role, str))
    if isinstance(resources, dict):
        for resource in resources.values():
            if isinstance(resource, dict) and isinstance(resource.get("roles"), list):
                observed_roles.update(role for role in resource["roles"] if isinstance(role, str))
    if observed_roles.intersection(PROHIBITED_BUILTIN_ROLES):
        raise RuntimeError("Audit token contains a prohibited built-in administrative role")
    return sorted(actual_roles)
