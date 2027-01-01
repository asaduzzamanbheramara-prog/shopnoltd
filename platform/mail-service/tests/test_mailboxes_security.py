import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

# Allow pytest to run from the repository root or this service directory.
SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.api import mailboxes


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, domain, existing=None):
        self.domain = domain
        self.existing = existing
        self.added = []
        self.commit_count = 0
        self.committed = False
        self.rolled_back = False
        self.refreshed = False

    async def execute(self, statement):
        sql = str(statement).lower()
        if "from mailboxes" in sql:
            return FakeResult(self.existing)
        return FakeResult(self.domain)

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        if self.added and not getattr(self.added[0], "id", None):
            self.added[0].id = "mailbox-op-123456"

    async def commit(self):
        self.commit_count += 1
        self.committed = True

    async def rollback(self):
        self.rolled_back = True

    async def refresh(self, _value):
        self.refreshed = True


def run(coro):
    return asyncio.run(coro)


def setup(monkeypatch, provider):
    domain = SimpleNamespace(id="domain-1", name="example.test", verification_status="verified", verified_at="2027-01-02T00:00:00Z")
    session = FakeSession(domain)
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "mailcow")
    monkeypatch.setattr(mailboxes, "call_mailcow", provider)
    return session


def test_mailbox_remains_inactive_until_verified_activation(monkeypatch):
    captured = {}

    async def provider(action, payload):
        captured.update(action=action, payload=payload)
        return [{"type": "success", "msg": "mailbox added"}]

    session = setup(monkeypatch, provider)
    result = run(
        mailboxes.add(
            "domain-1",
            mailboxes.MailboxIn(local_part="alice", quota_mb=512),
            response=SimpleNamespace(status_code=201),
            user={"tenant_id": "tenant-1"},
            s=session,
        )
    )

    assert captured["action"] == "add/mailbox"
    password = captured["payload"]["password"]
    assert password != "change-me-immediately"
    assert len(password) >= 32
    assert captured["payload"]["password2"] == password
    assert captured["payload"]["active"] == "0"
    assert "password" not in result
    assert result["active"] is False
    assert result["status"] == "activation_pending"
    assert session.added[0].active is False
    assert session.added[0].provisioning_status == "activation_pending"
    assert result["activation_required"] is True
    assert session.commit_count == 2
    assert session.rolled_back is False


def test_dms_provider_receives_stable_mailbox_row_id(monkeypatch):
    captured = {}

    async def dms_provider(address, password, quota_mb, operation_id, domain_authorization):
        captured.update(address=address, password=password, quota_mb=quota_mb, operation_id=operation_id, domain_authorization=domain_authorization)
        return {"status": "created", "address": address, "operation_id": operation_id}

    domain = SimpleNamespace(id="domain-1", name="example.test", owner_user_id="user-1", verification_status="verified", verified_at="2027-01-02T00:00:00Z")
    session = FakeSession(domain)
    monkeypatch.setattr(mailboxes.settings, "dms_domain_authorization_key", "k" * 48)
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "dms")
    monkeypatch.setattr(mailboxes, "create_dms_mailbox", dms_provider)

    result = run(
        mailboxes.add(
            "domain-1",
            mailboxes.MailboxIn(local_part="alice", quota_mb=512),
            response=SimpleNamespace(status_code=201),
            user={"tenant_id": "tenant-1", "sub": "user-1"},
            s=session,
        )
    )

    assert captured["address"] == "alice@example.test"
    assert captured["operation_id"] == result["id"] == "mailbox-op-123456"
    assert captured["quota_mb"] == 512
    assert captured["domain_authorization"]
    assert len(captured["password"]) >= 32
    assert "password" not in result
    assert result["status"] == "activation_pending"
    assert session.commit_count == 2


def test_provider_timeout_persists_unknown_state_and_does_not_rollback_row(monkeypatch):
    async def provider(_action, _payload):
        raise RuntimeError("provider timeout")

    session = setup(monkeypatch, provider)
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", quota_mb=512),
                response=SimpleNamespace(status_code=201),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert raised.value.status_code == 502
    assert "provider timeout" not in raised.value.detail
    assert session.commit_count == 2
    assert session.rolled_back is False
    assert session.added[0].provisioning_status == "provisioning_unknown"


def test_duplicate_mailbox_request_returns_existing_state_without_provider_call(monkeypatch):
    calls = []

    async def provider(_action, _payload):
        calls.append(True)
        return [{"type": "success"}]

    existing = SimpleNamespace(
        id="mailbox-op-123456",
        tenant_id="tenant-1",
        full_address="alice@example.test",
        active=False,
        provisioning_status="provisioning_unknown",
    )
    domain = SimpleNamespace(id="domain-1", name="example.test", verification_status="verified", verified_at="2027-01-02T00:00:00Z")
    session = FakeSession(domain, existing=existing)
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "mailcow")
    monkeypatch.setattr(mailboxes, "call_mailcow", provider)
    response = SimpleNamespace(status_code=201)

    result = run(
        mailboxes.add(
            "domain-1",
            mailboxes.MailboxIn(local_part="alice", quota_mb=512),
            response=response,
            user={"tenant_id": "tenant-1"},
            s=session,
        )
    )

    assert response.status_code == 200
    assert result["reused"] is True
    assert result["status"] == "provisioning_unknown"
    assert calls == []
    assert session.commit_count == 0


def test_duplicate_address_owned_by_another_tenant_is_not_disclosed(monkeypatch):
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "smtp")
    async def provider(_action, _payload):
        raise AssertionError("provider must not be called")

    existing = SimpleNamespace(
        id="mailbox-op-123456",
        tenant_id="other-tenant",
        full_address="alice@example.test",
        active=False,
        provisioning_status="pending",
    )
    domain = SimpleNamespace(id="domain-1", name="example.test", verification_status="verified", verified_at="2027-01-02T00:00:00Z")
    session = FakeSession(domain, existing=existing)

    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", quota_mb=512),
                response=SimpleNamespace(status_code=201),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )
    assert raised.value.status_code == 409


def test_mailbox_listing_requires_admin_authentication():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(mailboxes.list_mb).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is mailboxes.admin


def test_owner_assignment_fails_closed_without_verified_membership_lookup(monkeypatch):
    from app.schemas.schemas import MailboxOwnerIn

    mailbox = SimpleNamespace(
        id="mailbox-1", tenant_id="tenant-1", owner_user_id=None,
        full_address="alice@example.test",
    )
    session = FakeSession(None, existing=mailbox)
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.assign_owner(
                "mailbox-1",
                MailboxOwnerIn(owner_user_id="keycloak-subject-1"),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )
    assert raised.value.status_code == 503
    assert session.committed is False
    assert session.rolled_back is False


def test_mailbox_owner_assignment_requires_admin_dependency():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(mailboxes.assign_owner).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is mailboxes.admin



def test_owner_assignment_uses_verified_membership_and_enforces_tenant(monkeypatch):
    from app.schemas.schemas import MailboxOwnerIn

    mailbox = SimpleNamespace(
        id="mailbox-1", tenant_id="tenant-1", owner_user_id=None,
        full_address="alice@example.test",
    )
    session = FakeSession(None, existing=mailbox)

    async def lookup(user_id):
        assert user_id == "keycloak-user-1"
        return {"keycloak_id": user_id, "tenant_id": "tenant-1", "active": True}

    monkeypatch.setattr(mailboxes, "lookup_active_membership", lookup)
    result = run(mailboxes.assign_owner(
        "mailbox-1", MailboxOwnerIn(owner_user_id="keycloak-user-1"),
        user={"tenant_id": "tenant-1"}, s=session,
    ))
    assert result["owner_user_id"] == "keycloak-user-1"
    assert mailbox.owner_user_id == "keycloak-user-1"
    assert session.commit_count == 1


def test_owner_assignment_rejects_cross_tenant_membership(monkeypatch):
    from app.schemas.schemas import MailboxOwnerIn

    mailbox = SimpleNamespace(
        id="mailbox-1", tenant_id="tenant-1", owner_user_id=None,
        full_address="alice@example.test",
    )
    session = FakeSession(None, existing=mailbox)

    async def lookup(_user_id):
        return {"keycloak_id": "other-user", "tenant_id": "tenant-2", "active": True}

    monkeypatch.setattr(mailboxes, "lookup_active_membership", lookup)
    with pytest.raises(HTTPException) as raised:
        run(mailboxes.assign_owner(
            "mailbox-1", MailboxOwnerIn(owner_user_id="other-user"),
            user={"tenant_id": "tenant-1"}, s=session,
        ))
    assert raised.value.status_code == 404
    assert mailbox.owner_user_id is None
    assert session.commit_count == 0



def test_mailbox_provisioning_rejects_unverified_domain_before_provider_call(monkeypatch):
    calls = []

    async def provider(*_args, **_kwargs):
        calls.append(True)
        raise AssertionError("provider must not be called")

    domain = SimpleNamespace(
        id="domain-1", name="example.test",
        verification_status="pending", verified_at=None,
    )
    session = FakeSession(domain)
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "dms")
    monkeypatch.setattr(mailboxes, "create_dms_mailbox", provider)

    with pytest.raises(HTTPException) as raised:
        run(mailboxes.add(
            "domain-1",
            mailboxes.MailboxIn(local_part="alice", quota_mb=512),
            response=SimpleNamespace(status_code=201),
            user={"tenant_id": "tenant-1"},
            s=session,
        ))
    assert raised.value.status_code == 409
    assert "DNS-verified" in raised.value.detail
    assert calls == []
    assert session.added == []
