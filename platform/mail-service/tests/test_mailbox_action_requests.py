import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.api import mailboxes


def run(coro):
    return asyncio.run(coro)


class Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class Session:
    def __init__(self, mailbox):
        self.mailbox = mailbox
        self.commits = 0
        self.statement = None

    async def execute(self, statement):
        self.statement = str(statement).lower()
        return Result(self.mailbox)

    async def commit(self):
        self.commits += 1


def user(**overrides):
    claims = {
        "sub": "keycloak-user-1",
        "tenant_id": "tenant-1",
        "email": "owner@example.com",
        "email_verified": True,
    }
    claims.update(overrides)
    return claims


def mailbox(**overrides):
    values = {
        "id": "mailbox-123",
        "tenant_id": "tenant-1",
        "owner_user_id": "keycloak-user-1",
        "full_address": "owner@shopnoltd.dpdns.org",
        "active": False,
        "provisioning_status": "activation_pending",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def configure(monkeypatch, *, purpose="activation", state=None):
    monkeypatch.setattr(mailboxes.settings, "mail_frontend_base_url", "https://shopnoltd.dpdns.org")
    issued = []
    sent = []

    async def issue(session, **kwargs):
        issued.append(kwargs)
        return SimpleNamespace(id="token-row-1"), "raw-high-entropy-token-abcdefghijklmnopqrstuvwxyz"

    async def send(recipient, subject, text_body, html_body):
        sent.append((recipient, subject, text_body, html_body))

    async def consume(session, **kwargs):
        return {"id": "token-row-1"}

    monkeypatch.setattr(mailboxes, "issue_mailbox_action_token", issue)
    monkeypatch.setattr(mailboxes, "send_transactional_email", send)
    monkeypatch.setattr(mailboxes, "consume_mailbox_action_token", consume)
    return issued, sent


def test_activation_request_requires_boolean_verified_keycloak_email():
    with pytest.raises(HTTPException) as raised:
        mailboxes._verified_email(user(email_verified="true"))
    assert raised.value.status_code == 403
    with pytest.raises(HTTPException):
        mailboxes._verified_email(user(email_verified=False))
    assert mailboxes._verified_email(user()) == "owner@example.com"


def test_activation_request_sends_only_to_verified_owner_address(monkeypatch):
    issued, sent = configure(monkeypatch)
    session = Session(mailbox())
    result = run(mailboxes.request_mailbox_activation(
        "mailbox-123", user=user(), s=session,
    ))
    assert result["accepted"] is True
    assert issued[0] == {
        "mailbox_id": "mailbox-123",
        "user_id": "keycloak-user-1",
        "email": "owner@example.com",
        "purpose": "activation",
    }
    assert sent[0][0] == "owner@example.com"
    assert "raw-high-entropy-token" in sent[0][2]
    assert "raw-high-entropy-token" in sent[0][3]
    assert session.commits == 1
    assert "owner_user_id" in session.statement
    assert "tenant_id" in session.statement


def test_reset_request_requires_active_owned_mailbox(monkeypatch):
    issued, sent = configure(monkeypatch)
    session = Session(mailbox(active=True, provisioning_status="active"))
    result = run(mailboxes.request_mailbox_password_reset(
        "mailbox-123", user=user(), s=session,
    ))
    assert result["accepted"] is True
    assert issued[0]["purpose"] == "password_reset"
    assert sent[0][0] == "owner@example.com"
    assert "reset-password" in sent[0][2]


def test_unverified_identity_cannot_issue_token_or_send_mail(monkeypatch):
    issued, sent = configure(monkeypatch)
    with pytest.raises(HTTPException) as raised:
        run(mailboxes.request_mailbox_activation(
            "mailbox-123", user=user(email_verified=False), s=Session(mailbox()),
        ))
    assert raised.value.status_code == 403
    assert issued == []
    assert sent == []


def test_non_owner_gets_generic_response_without_sending_mail(monkeypatch):
    issued, sent = configure(monkeypatch)
    session = Session(None)
    result = run(mailboxes.request_mailbox_activation(
        "mailbox-123", user=user(), s=session,
    ))
    assert result["accepted"] is True
    assert issued == []
    assert sent == []


def test_activation_request_fails_closed_without_trusted_frontend_url(monkeypatch):
    issued, sent = configure(monkeypatch)
    monkeypatch.setattr(mailboxes.settings, "mail_frontend_base_url", "http://evil.example")
    with pytest.raises(HTTPException) as raised:
        run(mailboxes.request_mailbox_activation(
            "mailbox-123", user=user(), s=Session(mailbox()),
        ))
    assert raised.value.status_code == 503
    assert issued == []
    assert sent == []


def test_wrong_mailbox_state_does_not_send_reset_email(monkeypatch):
    issued, sent = configure(monkeypatch)
    result = run(mailboxes.request_mailbox_password_reset(
        "mailbox-123", user=user(), s=Session(mailbox(active=False)),
    ))
    assert result["accepted"] is True
    assert issued == []
    assert sent == []
