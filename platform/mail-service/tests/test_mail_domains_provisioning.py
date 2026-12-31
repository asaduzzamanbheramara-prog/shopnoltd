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

@pytest.fixture(autouse=True)
def use_mailcow_provider_for_existing_domain_tests(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "mail_provider", "mailcow")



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



def test_domain_inventory_requires_admin_authentication():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(domains.list_).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is domains.admin


class DomainReadResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        return self.value


class DomainOwnershipSession:
    def __init__(self, results):
        self.results = list(results)
        self.committed = False

    async def execute(self, _statement):
        return DomainReadResult(self.results.pop(0))

    async def commit(self):
        self.committed = True

    async def refresh(self, _domain):
        return None


def test_user_can_only_list_domains_assigned_to_own_subject():
    domain = SimpleNamespace(
        id="domain-1", name="alice.mail.example.test", active=True, is_free=True
    )
    session = DomainOwnershipSession([[domain]])
    result = asyncio.run(
        domains.list_mine(user={"sub": "kc-user-1"}, s=session)
    )
    assert result == [{
        "id": "domain-1",
        "name": "alice.mail.example.test",
        "active": True,
        "is_free": True,
    }]


def test_admin_can_assign_one_free_email_domain_to_user():
    domain = SimpleNamespace(
        id="domain-1", name="alice.mail.example.test", owner_user_id=None,
        is_free=False, active=True,
    )
    session = DomainOwnershipSession([domain, None])
    result = asyncio.run(
        domains.assign_owner(
            "domain-1",
            domains.DomainOwnerIn(owner_user_id="kc-user-1", is_free=True),
            user={"roles": ["admin"]},
            s=session,
        )
    )
    assert domain.owner_user_id == "kc-user-1"
    assert domain.is_free is True
    assert session.committed is True
    assert result["is_free"] is True


def test_admin_can_unassign_email_domain_and_clear_free_entitlement():
    domain = SimpleNamespace(
        id="domain-1", name="alice.mail.example.test", owner_user_id="kc-user-1",
        is_free=True, active=True,
    )
    session = DomainOwnershipSession([domain])
    result = asyncio.run(
        domains.assign_owner(
            "domain-1",
            domains.DomainOwnerIn(owner_user_id="", is_free=False),
            user={"roles": ["admin"]},
            s=session,
        )
    )
    assert domain.owner_user_id is None
    assert domain.is_free is False
    assert result["owner_user_id"] is None
    assert session.committed is True


def test_admin_assignment_rejects_second_free_email_domain():
    domain = SimpleNamespace(
        id="domain-2", name="alice2.mail.example.test", owner_user_id=None,
        is_free=False, active=True,
    )
    existing = SimpleNamespace(id="domain-1")
    session = DomainOwnershipSession([domain, existing])
    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            domains.assign_owner(
                "domain-2",
                domains.DomainOwnerIn(owner_user_id="kc-user-1", is_free=True),
                user={"roles": ["admin"]},
                s=session,
            )
        )
    assert caught.value.status_code == 409
    assert session.committed is False


def test_user_domain_inventory_requires_authenticated_user():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(domains.list_mine).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is domains.current_user


def test_domain_owner_assignment_requires_admin_authentication():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(domains.assign_owner).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is domains.admin


def test_domain_model_has_database_unique_index_for_one_free_domain_per_user():
    from app.models.models import Domain

    index = next(
        item for item in Domain.__table__.indexes
        if item.name == "uq_domains_one_free_per_user"
    )
    assert index.unique is True
    assert "owner_user_id" in [column.name for column in index.columns]
    assert index.dialect_options["postgresql"]["where"] is not None


def test_smtp_only_provider_cannot_create_mail_domain(monkeypatch):
    from app.core.config import settings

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
    assert session.domain is None
    assert session.committed is False
    assert session.rolled_back is False
    provider.assert_not_awaited()


def test_domain_input_is_normalized_before_provider_provisioning():
    from app.schemas.schemas import DomainIn

    assert DomainIn(name="  Example.TEST. ").name == "example.test"


@pytest.mark.parametrize(
    "name",
    [
        "",
        "localhost",
        ".example.test",
        "example..test",
        "example.test..",
        "-bad.example",
        "bad-.example",
        "example.test/path",
        "example test",
        "a" * 254,
    ],
)
def test_domain_input_rejects_invalid_dns_names(name):
    from pydantic import ValidationError
    from app.schemas.schemas import DomainIn

    with pytest.raises(ValidationError):
        DomainIn(name=name)
