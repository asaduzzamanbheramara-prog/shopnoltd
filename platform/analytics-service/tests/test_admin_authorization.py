from app.core.security import realm_roles


def test_realm_roles_exclude_client_scoped_privileges():
    claims = {"roles": ["customer"], "realm_access": {"roles": ["tenant_owner"]}, "resource_access": {"analytics-service": {"roles": ["platform_admin"]}, "other": {"roles": ["admin"]}}}
    assert realm_roles(claims) == {"customer", "tenant_owner"}


def test_explicit_empty_realm_roles_are_authoritative():
    assert realm_roles({"roles": ["platform_admin"], "realm_roles": [], "resource_access": {"analytics-service": {"roles": ["platform_admin"]}}}) == set()
