from app.core.security import user_roles


def test_platform_roles_exclude_all_client_roles():
    claims = {"roles": ["customer"], "realm_access": {"roles": ["tenant_owner"]}, "resource_access": {"ai-platform": {"roles": ["platform_admin", "admin"]}, "other": {"roles": ["platform_admin"]}}}
    assert user_roles(claims) == {"customer", "tenant_owner"}


def test_explicit_empty_realm_roles_block_aggregate_fallback():
    assert user_roles({"roles": ["platform_admin"], "realm_roles": [], "resource_access": {"ai-platform": {"roles": ["platform_admin"]}}}) == set()
