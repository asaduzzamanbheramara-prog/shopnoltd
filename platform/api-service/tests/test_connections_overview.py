from app.core.connections_overview import build_connections_overview


def test_connections_overview_summarizes_user_scoped_provider_data():
    providers = [
        {"provider": "google", "configured": True},
        {"provider": "microsoft", "configured": False},
    ]
    connections = [
        {"id": "one", "status": "connected", "access_token_ref": "secret-ref", "metadata": {"private": True}},
        {"id": "two", "status": "pending"},
    ]
    capabilities = [{"platform": "gmail", "action": "read"}]

    result = build_connections_overview(providers, connections, capabilities)

    assert result["version"] == 1
    assert result["scope"] == "authenticated_user"
    assert result["providers"] == providers
    assert result["connections"] == [
        {"id": "one", "status": "connected"},
        {"id": "two", "status": "pending"},
    ]
    assert "access_token_ref" not in result["connections"][0]
    assert "metadata" not in result["connections"][0]
    assert result["capabilities"] == capabilities
    assert result["summary"] == {
        "provider_count": 2,
        "configured_provider_count": 1,
        "connected_account_count": 1,
        "connection_count": 2,
        "capability_count": 1,
    }


def test_connections_overview_fails_closed_on_unexpected_downstream_shapes():
    result = build_connections_overview(
        {"unexpected": "provider payload"},
        None,
        "unexpected capabilities payload",
    )

    assert result["providers"] == []
    assert result["connections"] == []
    assert result["capabilities"] == []
    assert result["summary"] == {
        "provider_count": 0,
        "configured_provider_count": 0,
        "connected_account_count": 0,
        "connection_count": 0,
        "capability_count": 0,
    }


def test_connections_overview_ignores_non_object_items_in_summary_counts():
    result = build_connections_overview(
        [{"configured": True}, "invalid"],
        [{"status": "connected"}, None],
        [{"action": "read"}],
    )

    assert result["summary"]["configured_provider_count"] == 1
    assert result["summary"]["connected_account_count"] == 1


def test_connections_overview_does_not_mask_downstream_authorization_failures():
    import asyncio
    from unittest.mock import AsyncMock, patch

    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials

    from app.api import v1

    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-user-token")

    async def downstream_call(_method, url, _token):
        if url.endswith("/providers"):
            raise HTTPException(status_code=403, detail="Forbidden")
        if url.endswith("/connections"):
            return []
        return []

    async def run():
        with patch.object(v1, "omnichannel_user_token", new=AsyncMock(return_value="valid-user-token")):
            with patch.object(v1, "call", side_effect=downstream_call):
                return await v1.connections_overview(credentials)

    try:
        asyncio.run(run())
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("Downstream authorization failure must not be converted to HTTP 200")


def test_connections_overview_reports_transient_failure_as_degraded():
    import asyncio
    from unittest.mock import AsyncMock, patch

    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials

    from app.api import v1

    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-user-token")

    async def downstream_call(_method, url, _token):
        if url.endswith("/providers"):
            raise HTTPException(status_code=503, detail="Unavailable")
        if url.endswith("/connections"):
            return [{"id": "account-1", "status": "connected"}]
        return [{"platform": "gmail", "action": "read"}]

    async def run():
        with patch.object(v1, "omnichannel_user_token", new=AsyncMock(return_value="valid-user-token")):
            with patch.object(v1, "call", side_effect=downstream_call):
                return await v1.connections_overview(credentials)

    result = asyncio.run(run())
    assert result["health"]["status"] == "degraded"
    assert result["health"]["components"] == {
        "providers": "unavailable",
        "connections": "available",
        "capabilities": "available",
    }
    assert result["summary"]["connected_account_count"] == 1
