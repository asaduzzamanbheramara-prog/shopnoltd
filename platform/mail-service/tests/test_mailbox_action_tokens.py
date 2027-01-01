import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.core.mailbox_action_tokens import (
    consume_mailbox_action_token,
    issue_mailbox_action_token,
    token_digest,
)


class FakeResult:
    def __init__(self, row=None):
        self.row = row

    def one_or_none(self):
        return self.row

    def first(self):
        return self.row


class FakeSession:
    def __init__(self, row=None):
        self.row = row
        self.statements = []
        self.added = []
        self.flush_count = 0

    async def execute(self, statement):
        self.statements.append(str(statement).lower())
        return FakeResult(self.row)

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        self.flush_count += 1


def run(coro):
    return asyncio.run(coro)


def test_token_digest_is_sha256_and_rejects_short_input():
    raw = "a" * 43
    digest = token_digest(raw)
    assert len(digest) == 64
    assert digest != raw
    with pytest.raises(ValueError):
        token_digest("short")


def test_issue_token_persists_only_digest_and_expires_in_30_minutes():
    session = FakeSession()
    record, raw = run(issue_mailbox_action_token(
        session,
        mailbox_id="mailbox-1",
        user_id="user-1",
        email="ALICE@example.test",
        purpose="activation",
    ))

    assert len(raw) >= 40
    assert record.token_hash == token_digest(raw)
    assert raw not in record.token_hash
    assert record.email == "alice@example.test"
    assert record.purpose == "activation"
    assert record.expires_at > record.created_at
    assert (record.expires_at - record.created_at).total_seconds() == 1800
    assert session.added == [record]
    assert session.flush_count == 1
    assert "consumed_at is null" in session.statements[0]
    assert "mailbox_id" in session.statements[0]


def test_consume_uses_atomic_single_use_and_expiry_predicates():
    row = SimpleNamespace(
        id="token-row-1",
        mailbox_id="mailbox-1",
        user_id="user-1",
        email="alice@example.test",
        purpose="password_reset",
    )
    session = FakeSession(row)
    result = run(consume_mailbox_action_token(
        session,
        raw_token="b" * 43,
        purpose="password_reset",
    ))

    assert result == {
        "id": "token-row-1",
        "mailbox_id": "mailbox-1",
        "user_id": "user-1",
        "email": "alice@example.test",
        "purpose": "password_reset",
    }
    statement = session.statements[0]
    assert "update mailbox_action_tokens" in statement
    assert "consumed_at is null" in statement
    assert "expires_at" in statement
    assert "returning" in statement


def test_expired_or_replayed_token_returns_none():
    session = FakeSession(None)
    result = run(consume_mailbox_action_token(
        session,
        raw_token="c" * 43,
        purpose="activation",
    ))
    assert result is None


def test_invalid_purpose_is_rejected_before_database_access():
    session = FakeSession()
    with pytest.raises(ValueError):
        run(issue_mailbox_action_token(
            session,
            mailbox_id="mailbox-1",
            user_id="user-1",
            email="alice@example.test",
            purpose="other",
        ))
    assert session.statements == []
    assert session.added == []
