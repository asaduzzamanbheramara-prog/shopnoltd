import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.api import mailboxes
from app.schemas.schemas import MailboxPasswordChangeIn


class Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class Session:
    def __init__(self, mailbox):
        self.mailbox = mailbox
        self.domain = SimpleNamespace(
            id="domain-1", name="example.test", tenant_id="tenant-1",
            verification_status="verified", verified_at="2027-01-02T00:00:00Z",
        )
        self.statement = None

    async def execute(self, statement):
        self.statement = str(statement).lower()
        return Result(self.domain if "from domains" in self.statement else self.mailbox)


def run(coro):
    return asyncio.run(coro)


def owned_mailbox(**overrides):
    values = {
        "id": "mailbox-123",
        "domain_id": "domain-1",
        "tenant_id": "tenant-1",
        "owner_user_id": "user-1",
        "full_address": "alice@example.test",
        "active": True,
        "provisioning_status": "active",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_owner_can_change_password_for_active_dms_mailbox(monkeypatch):
    calls = []

    async def change(address, password, operation_id, domain_authorization):
        calls.append((address, password, operation_id, domain_authorization))
        return {"status": "updated", "address": address, "operation_id": operation_id, "replayed": False}

    monkeypatch.setattr(mailboxes.settings, "mail_provider", "dms")
    monkeypatch.setattr(mailboxes.settings, "dms_domain_authorization_key", "k" * 48)
    monkeypatch.setattr(mailboxes, "change_dms_mailbox_password", change)
    session = Session(owned_mailbox())
    secret = "new-mailbox-password-123"

    result = run(mailboxes.change_my_mailbox_password(
        "mailbox-123",
        MailboxPasswordChangeIn(password=secret),
        user={"sub": "user-1", "tenant_id": "tenant-1"},
        s=session,
    ))

    assert result["status"] == "updated"
    assert result["address"] == "alice@example.test"
    assert secret not in str(result)
    assert calls[0][0] == "alice@example.test"
    assert calls[0][1] == secret
    assert len(calls[0][2]) == 36
    assert calls[0][3]
    assert "owner_user_id" in session.statement
    assert "tenant_id" in session.statement


def test_other_user_cannot_change_mailbox_password(monkeypatch):
    async def forbidden(*_args):
        raise AssertionError("provider must not be called")

    monkeypatch.setattr(mailboxes.settings, "mail_provider", "dms")
    monkeypatch.setattr(mailboxes, "change_dms_mailbox_password", forbidden)
    session = Session(None)

    with pytest.raises(HTTPException) as raised:
        run(mailboxes.change_my_mailbox_password(
            "mailbox-123",
            MailboxPasswordChangeIn(password="new-mailbox-password-123"),
            user={"sub": "other-user", "tenant_id": "tenant-1"},
            s=session,
        ))
    assert raised.value.status_code == 404
    assert "owner_user_id" in session.statement
    assert "tenant_id" in session.statement


def test_inactive_mailbox_cannot_change_password(monkeypatch):
    async def forbidden(*_args):
        raise AssertionError("provider must not be called")

    monkeypatch.setattr(mailboxes.settings, "mail_provider", "dms")
    monkeypatch.setattr(mailboxes, "change_dms_mailbox_password", forbidden)
    session = Session(owned_mailbox(active=False, provisioning_status="activation_pending"))

    with pytest.raises(HTTPException) as raised:
        run(mailboxes.change_my_mailbox_password(
            "mailbox-123",
            MailboxPasswordChangeIn(password="new-mailbox-password-123"),
            user={"sub": "user-1", "tenant_id": "tenant-1"},
            s=session,
        ))
    assert raised.value.status_code == 409


def test_password_change_fails_closed_for_non_dms_provider(monkeypatch):
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "smtp")
    session = Session(owned_mailbox())

    with pytest.raises(HTTPException) as raised:
        run(mailboxes.change_my_mailbox_password(
            "mailbox-123",
            MailboxPasswordChangeIn(password="new-mailbox-password-123"),
            user={"sub": "user-1", "tenant_id": "tenant-1"},
            s=session,
        ))
    assert raised.value.status_code == 503


def test_password_change_provider_error_is_redacted(monkeypatch):
    async def fail(*_args):
        raise mailboxes.DMSProvisioningError("secret-containing provider error")

    monkeypatch.setattr(mailboxes.settings, "dms_domain_authorization_key", "k" * 48)
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "dms")
    monkeypatch.setattr(mailboxes, "change_dms_mailbox_password", fail)

    with pytest.raises(HTTPException) as raised:
        run(mailboxes.change_my_mailbox_password(
            "mailbox-123",
            MailboxPasswordChangeIn(password="new-mailbox-password-123"),
            user={"sub": "user-1", "tenant_id": "tenant-1"},
            s=Session(owned_mailbox()),
        ))
    assert raised.value.status_code == 503
    assert "secret-containing" not in raised.value.detail


def test_password_schema_rejects_control_characters():
    with pytest.raises(ValidationError):
        MailboxPasswordChangeIn(password="new-password-123\nInjected")
