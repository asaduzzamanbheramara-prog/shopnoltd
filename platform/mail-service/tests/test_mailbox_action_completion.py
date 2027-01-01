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
from app.schemas.schemas import MailboxActionCompleteIn


def run(coro):
    return asyncio.run(coro)


class Result:
    def __init__(self, value=None, rowcount=1):
        self.value = value
        self.rowcount = rowcount

    def scalar_one_or_none(self):
        return self.value


class Session:
    def __init__(self, mailbox=None):
        self.mailbox = mailbox
        self.domain = SimpleNamespace(
            id="domain-1", name="example.test", tenant_id="tenant-1",
            verification_status="verified", verified_at="2027-01-02T00:00:00Z",
        )
        self.commits = 0
        self.rollbacks = 0
        self.statement = None

    async def execute(self, statement):
        self.statement = str(statement).lower()
        return Result(self.domain if "from domains" in self.statement else self.mailbox)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def mailbox(*, active=False, status="activation_pending"):
    return SimpleNamespace(
        id="mb-1", owner_user_id="user-1", tenant_id="tenant-1", domain_id="domain-1",
        full_address="alice@example.test", active=active, provisioning_status=status,
    )


def payload():
    return MailboxActionCompleteIn(
        token="a" * 43,
        password="a-strong-new-password-123",
    )


def configure(monkeypatch, *, claim=None, provider_error=None, finalized=True):
    monkeypatch.setattr(mailboxes.settings, "mail_provider", "dms")
    monkeypatch.setattr(mailboxes.settings, "dms_domain_authorization_key", "k" * 48)
    claims = []
    completions = []
    provider_calls = []

    async def claim_token(session, **kwargs):
        claims.append(kwargs)
        return claim or {
            "id": "token-1", "mailbox_id": "mb-1", "user_id": "user-1",
            "purpose": "activation", "operation_id": "op-stable-12345678",
        }

    async def complete_token(session, **kwargs):
        completions.append(kwargs)
        return finalized

    async def change(address, password, operation_id, domain_authorization):
        provider_calls.append((address, password, operation_id, domain_authorization))
        if provider_error:
            raise provider_error

    monkeypatch.setattr(mailboxes, "claim_mailbox_action_token", claim_token)
    monkeypatch.setattr(mailboxes, "complete_mailbox_action_token", complete_token)
    monkeypatch.setattr(mailboxes, "change_dms_mailbox_password", change)
    return claims, completions, provider_calls


def test_activation_completion_sets_mailbox_active_only_after_provider_success(monkeypatch):
    claims, completions, calls = configure(monkeypatch)
    box = mailbox()
    session = Session(box)
    result = run(mailboxes._complete_mailbox_action("activation", payload(), session))

    assert result == {"status": "activated", "address": "alice@example.test"}
    assert calls[0][:3] == ("alice@example.test", "a-strong-new-password-123", "op-stable-12345678")
    assert calls[0][3]
    assert box.active is True
    assert box.provisioning_status == "active"
    assert completions == [{"token_id": "token-1", "operation_id": "op-stable-12345678"}]
    assert session.commits == 2


def test_password_reset_keeps_active_mailbox_active(monkeypatch):
    reset_claim = {
        "id": "token-2", "mailbox_id": "mb-1", "user_id": "user-1",
        "purpose": "password_reset", "operation_id": "op-reset-12345678",
    }
    _, _, calls = configure(monkeypatch, claim=reset_claim)
    box = mailbox(active=True, status="active")
    result = run(mailboxes._complete_mailbox_action("password_reset", payload(), Session(box)))

    assert result["status"] == "password_updated"
    assert box.active is True
    assert box.provisioning_status == "active"
    assert calls[0][2] == "op-reset-12345678"
    assert calls[0][3]


def test_provider_failure_keeps_token_retryable_and_mailbox_inactive(monkeypatch):
    _, completions, calls = configure(
        monkeypatch, provider_error=mailboxes.DMSProvisioningError("private provider detail")
    )
    box = mailbox()
    session = Session(box)
    with pytest.raises(HTTPException) as raised:
        run(mailboxes._complete_mailbox_action("activation", payload(), session))

    assert raised.value.status_code == 503
    assert "private provider detail" not in str(raised.value.detail)
    assert box.active is False
    assert box.provisioning_status == "activation_pending"
    assert completions == []
    assert len(calls) == 1
    assert session.commits == 1


def test_invalid_or_replayed_token_never_calls_provider(monkeypatch):
    configure(monkeypatch, claim=None)
    async def no_claim(session, **kwargs):
        return None
    monkeypatch.setattr(mailboxes, "claim_mailbox_action_token", no_claim)
    with pytest.raises(HTTPException) as raised:
        run(mailboxes._complete_mailbox_action("activation", payload(), Session(mailbox())))
    assert raised.value.status_code == 400


def test_mailbox_owner_mismatch_consumes_claim_without_provider(monkeypatch):
    _, completions, calls = configure(monkeypatch)
    session = Session(None)
    with pytest.raises(HTTPException) as raised:
        run(mailboxes._complete_mailbox_action("activation", payload(), session))
    assert raised.value.status_code == 400
    assert completions
    assert calls == []
    assert "owner_user_id" in session.statement


def test_activation_requires_expected_pending_state(monkeypatch):
    _, completions, calls = configure(monkeypatch)
    box = mailbox(active=True, status="active")
    with pytest.raises(HTTPException) as raised:
        run(mailboxes._complete_mailbox_action("activation", payload(), Session(box)))
    assert raised.value.status_code == 400
    assert completions
    assert calls == []


def test_database_finalization_failure_does_not_claim_success(monkeypatch):
    _, _, calls = configure(monkeypatch, finalized=False)
    box = mailbox()
    with pytest.raises(HTTPException) as raised:
        run(mailboxes._complete_mailbox_action("activation", payload(), Session(box)))
    assert raised.value.status_code == 503
    assert box.active is False
    assert calls[0][2] == "op-stable-12345678"
    assert calls[0][3]


def test_action_completion_schema_rejects_short_or_control_character_password():
    with pytest.raises(ValidationError):
        MailboxActionCompleteIn(token="a" * 43, password="short")
    with pytest.raises(ValidationError):
        MailboxActionCompleteIn(token="a" * 43, password="a" * 15 + "\n")


def test_action_completion_requires_long_random_token():
    with pytest.raises(ValidationError):
        MailboxActionCompleteIn(token="short", password="a-strong-new-password-123")
