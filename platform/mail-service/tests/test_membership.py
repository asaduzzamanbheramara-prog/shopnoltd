import asyncio
import sys
from pathlib import Path

import httpx
import pytest

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.core.config import settings
from app.providers import membership
from app.providers.membership import MembershipLookupError, lookup_active_membership


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "oauth_service_url", "https://oauth-service.shopno.svc")
    monkeypatch.setattr(settings, "oauth_service_internal_key", "test-internal-key")


@pytest.mark.parametrize(
    "subject",
    [
        "",
        "../admin",
        "subject?query=1",
        "subject#fragment",
        "subject with spaces",
        "subject\\nheader",
        "a" * 65,
    ],
)
def test_membership_lookup_rejects_unsafe_subject_before_network(monkeypatch, configured, subject):
    def unexpected_client(*args, **kwargs):
        pytest.fail("network must not be called for an unsafe identity")

    monkeypatch.setattr(membership.httpx, "AsyncClient", unexpected_client)
    with pytest.raises(MembershipLookupError, match="invalid identity"):
        asyncio.run(lookup_active_membership(subject))


@pytest.mark.parametrize(
    "url,key",
    [
        ("", "test-internal-key"),
        ("https://oauth-service.shopno.svc", ""),
        ("https://oauth-service.shopno.svc", "CHANGE_ME"),
        ("https://oauth-service.shopno.svc", "CHANGE_ME_INTERNAL_KEY"),
    ],
)
def test_membership_lookup_fails_closed_without_internal_configuration(monkeypatch, url, key):
    monkeypatch.setattr(settings, "oauth_service_url", url)
    monkeypatch.setattr(settings, "oauth_service_internal_key", key)
    with pytest.raises(MembershipLookupError, match="not configured"):
        asyncio.run(lookup_active_membership("user-123"))


class FakeResponse:
    def __init__(self, data=None, error=None):
        self._data = data
        self._error = error

    def raise_for_status(self):
        if self._error:
            raise self._error

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


class FakeClient:
    def __init__(self, response, captured):
        self.response = response
        self.captured = captured

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, headers):
        self.captured.update(url=url, headers=headers)
        return self.response


def install_response(monkeypatch, response, captured):
    def factory(**kwargs):
        captured["client_options"] = kwargs
        return FakeClient(response, captured)

    monkeypatch.setattr(membership.httpx, "AsyncClient", factory)


def test_membership_lookup_returns_only_verified_active_tenant(monkeypatch, configured):
    captured = {}
    install_response(
        monkeypatch,
        FakeResponse({"keycloak_id": "user-123", "tenant_id": "tenant-9", "active": True}),
        captured,
    )
    result = asyncio.run(lookup_active_membership("user-123"))
    assert result == {"keycloak_id": "user-123", "tenant_id": "tenant-9", "active": True}
    assert captured["url"] == (
        "https://oauth-service.shopno.svc/api/v1/users/internal/user-123/mailbox-membership"
    )
    assert captured["headers"] == {"X-Account-Provisioning-Key": "test-internal-key"}
    assert captured["client_options"]["trust_env"] is False
    assert captured["client_options"]["follow_redirects"] is False
    assert captured["client_options"]["timeout"].read == 4.0


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        {"keycloak_id": "different-user", "tenant_id": "tenant-9", "active": True},
        {"keycloak_id": "user-123", "tenant_id": "", "active": True},
        {"keycloak_id": "user-123", "tenant_id": "tenant-9", "active": False},
        {"keycloak_id": "user-123", "tenant_id": "tenant-9", "active": 1},
    ],
)
def test_membership_lookup_rejects_invalid_or_inactive_response(
    monkeypatch, configured, data
):
    install_response(monkeypatch, FakeResponse(data), {})
    with pytest.raises(MembershipLookupError, match="response is invalid"):
        asyncio.run(lookup_active_membership("user-123"))


def test_membership_lookup_hides_unauthorized_response_details(monkeypatch, configured):
    error = httpx.HTTPStatusError(
        "sensitive upstream response",
        request=httpx.Request("GET", "https://oauth-service.shopno.svc/internal"),
        response=httpx.Response(401),
    )
    install_response(monkeypatch, FakeResponse(error=error), {})
    with pytest.raises(MembershipLookupError, match="lookup failed") as exc:
        asyncio.run(lookup_active_membership("user-123"))
    assert "sensitive" not in str(exc.value)
