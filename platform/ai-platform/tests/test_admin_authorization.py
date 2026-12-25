from app.core.security import user_roles


def test_platform_roles_exclude_all_client_roles():
    claims = {"roles": ["customer"], "realm_access": {"roles": ["tenant_owner"]}, "resource_access": {"ai-platform": {"roles": ["platform_admin", "admin"]}, "other": {"roles": ["platform_admin"]}}}
    assert user_roles(claims) == {"customer", "tenant_owner"}


def test_explicit_empty_realm_roles_block_aggregate_fallback():
    assert user_roles({"roles": ["platform_admin"], "realm_roles": [], "resource_access": {"ai-platform": {"roles": ["platform_admin"]}}}) == set()



def _verify_token(claims):
    import asyncio
    from unittest.mock import AsyncMock, patch

    from app.core import security

    async def run():
        with (
            patch.object(security.jwt, "get_unverified_header", return_value={"kid": "key-1"}),
            patch.object(security, "_jwks", new=AsyncMock(return_value={"keys": [{"kid": "key-1", "alg": "RS256"}]})),
            patch.object(security.jwt, "decode", return_value=claims) as decode,
            patch.object(security.settings, "keycloak_issuer", "https://auth.example/realms/shopnoltd"),
            patch.object(security.settings, "keycloak_audience", "ai-platform"),
        ):
            result = await security.verify_token("test-token")
            decode.assert_called_once()
            assert decode.call_args.kwargs["issuer"] == "https://auth.example/realms/shopnoltd"
            assert decode.call_args.kwargs["options"]["verify_aud"] is False
            return result

    return asyncio.run(run())


def test_ai_platform_audience_is_accepted():
    claims = {"sub": "service-user", "aud": ["ai-platform"], "azp": "ai-platform"}
    assert _verify_token(claims) == claims


def test_shopnoltd_web_account_audience_is_accepted_for_exact_clients():
    for client in ("shopnoltd-web", "web-portal"):
        claims = {"sub": "web-user", "aud": ["account"], "azp": client}
        assert _verify_token(claims) == claims


def test_account_audience_from_untrusted_client_is_rejected():
    import pytest

    claims = {"sub": "other-user", "aud": ["account"], "azp": "untrusted-client"}
    with pytest.raises(ValueError, match="not authorized"):
        _verify_token(claims)


def test_unrelated_audience_is_rejected_even_for_web_client():
    import pytest

    claims = {"sub": "other-user", "aud": ["billing-service"], "azp": "shopnoltd-web"}
    with pytest.raises(ValueError, match="not authorized"):
        _verify_token(claims)


def test_missing_or_malformed_audience_is_rejected():
    import pytest

    for audience in (None, 7, ["account", 7]):
        with pytest.raises(ValueError, match="malformed"):
            _verify_token({"sub": "web-user", "aud": audience, "azp": "shopnoltd-web"})
