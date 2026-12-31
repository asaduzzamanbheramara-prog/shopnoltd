import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

REPO_ROOT = Path(__file__).resolve().parents[3]
SERVICE_ROOT = REPO_ROOT / "platform" / "mail-service"
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))
if str(REPO_ROOT / "shared" / "libraries" / "python") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "shared" / "libraries" / "python"))

from app.api import domains
from app.core.config import settings


class FakeSession:
    def __init__(self):
        self.domain = None
        self.committed = False
        self.rolled_back = False

    def add(self, domain):
        self.domain = domain

    async def flush(self):
        self.domain.id = "domain-123"

    async def commit(self):
        self.committed = True

    async def refresh(self, _domain):
        return None

    async def rollback(self):
        self.rolled_back = True


def test_domain_is_active_only_after_mailcow_confirms_creation(monkeypatch):
    monkeypatch.setattr(settings, "mail_provider", "mailcow")
    session = FakeSession()
    monkeypatch.setattr(
        domains, "call_mailcow", AsyncMock(return_value=[{"type": "success", "msg": "domain added"}])
    )

    result = asyncio.run(
        domains.add(
            body=SimpleNamespace(name="example.test"),
            user={"tenant_id": "tenant-1"},
            s=session,
        )
    )

    assert session.committed
    assert not session.rolled_back
    assert session.domain.active is True
    assert result == {"id": "domain-123", "name": "example.test", "active": True}


@pytest.mark.parametrize(
    "provider_result",
    [
        [],
        [{"type": "danger", "msg": "internal provider detail"}],
        {"error": "internal provider detail"},
    ],
)
def test_domain_provider_failure_rolls_back_and_returns_sanitized_502(monkeypatch, provider_result):
    monkeypatch.setattr(settings, "mail_provider", "mailcow")
    session = FakeSession()
    monkeypatch.setattr(domains, "call_mailcow", AsyncMock(return_value=provider_result))

    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            domains.add(
                body=SimpleNamespace(name="example.test"),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert caught.value.status_code == 502
    assert caught.value.detail == "mail domain provider provisioning failed"
    assert "internal provider detail" not in caught.value.detail
    assert session.rolled_back
    assert not session.committed


def test_domain_provider_exception_is_not_reported_as_success(monkeypatch):
    monkeypatch.setattr(settings, "mail_provider", "mailcow")
    session = FakeSession()
    monkeypatch.setattr(
        domains,
        "call_mailcow",
        AsyncMock(side_effect=RuntimeError("sensitive provider response")),
    )

    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            domains.add(
                body=SimpleNamespace(name="example.test"),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert caught.value.status_code == 502
    assert session.rolled_back
    assert not session.committed


def test_domain_provisioning_fails_closed_for_smtp_provider(monkeypatch):
    monkeypatch.setattr(settings, "mail_provider", "smtp")
    session = FakeSession()
    provider = AsyncMock()
    monkeypatch.setattr(domains, "call_mailcow", provider)

    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            domains.add(
                body=SimpleNamespace(name="example.test"),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert caught.value.status_code == 503
    provider.assert_not_awaited()
    assert session.domain is None
    assert not session.committed



def test_domain_listing_requires_admin_dependency():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(domains.list_).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is domains.admin


def test_domain_listing_is_scoped_to_authenticated_tenant():
    class Scalars:
        def all(self):
            return [SimpleNamespace(id="domain-1", name="one.test", active=True)]

    class Result:
        def scalars(self):
            return Scalars()

    class ListingSession:
        statement = None

        async def execute(self, statement):
            self.statement = statement
            return Result()

    session = ListingSession()
    result = asyncio.run(domains.list_(user={"tenant_id": "tenant-1"}, s=session))

    assert result == [{"id": "domain-1", "name": "one.test", "active": True}]
    assert "domains.tenant_id" in str(session.statement)
    assert "tenant-1" in session.statement.compile().params.values()


def test_domain_creation_rejects_missing_tenant_claim(monkeypatch):
    monkeypatch.setattr(settings, "mail_provider", "mailcow")
    session = FakeSession()
    provider = AsyncMock()
    monkeypatch.setattr(domains, "call_mailcow", provider)

    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            domains.add(
                body=SimpleNamespace(name="example.test"),
                user={},
                s=session,
            )
        )

    assert caught.value.status_code == 401
    provider.assert_not_awaited()
    assert session.domain is None
    assert not session.committed


def test_domain_listing_rejects_missing_tenant_claim():
    class ListingSession:
        async def execute(self, _statement):
            raise AssertionError("database must not be queried without tenant identity")

    with pytest.raises(HTTPException) as caught:
        asyncio.run(domains.list_(user={}, s=ListingSession()))
    assert caught.value.status_code == 401
