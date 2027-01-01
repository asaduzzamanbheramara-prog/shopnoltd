from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import asyncio
import pytest

from app.services.accounting_ledger import (
    FxSnapshot,
    post_usd_ledger_entry,
    validate_fx_snapshot,
)


NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)


class FakeSession:
    def __init__(self, existing=None):
        self.existing = existing
        self.added = []
        self.flushes = 0
        self.commits = 0

    async def scalar(self, _query):
        return self.existing

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        self.flushes += 1


def quote(rate="1.00", source="test-provider", age=timedelta(minutes=5)):
    return FxSnapshot(Decimal(rate), source, NOW - age)


def post(session, **overrides):
    args = dict(
        tenant_id="tenant-1",
        user_id="user-1",
        entry_type="wallet_credit",
        native_amount=Decimal("10.00"),
        native_currency="EUR",
        fx_snapshot=quote("1.10"),
        idempotency_key="ledger-event-0001",
        transaction_id=uuid4(),
        now=NOW,
    )
    args.update(overrides)
    return asyncio.run(post_usd_ledger_entry(session, **args))


def test_posts_usd_snapshot_and_only_flushes_without_committing():
    session = FakeSession()
    entry = post(session)
    assert entry.native_amount == Decimal("10.00")
    assert entry.native_currency == "EUR"
    assert entry.usd_amount == Decimal("11.00000000")
    assert entry.fx_rate_to_usd == Decimal("1.100000000000")
    assert entry.fx_rate_source == "test-provider"
    assert entry.fx_rate_fetched_at == NOW - timedelta(minutes=5)
    assert session.added == [entry]
    assert session.flushes == 1
    assert session.commits == 0


def test_replay_with_same_payload_returns_existing_without_second_insert():
    txid = uuid4()
    existing = SimpleNamespace(
        user_id="user-1", transaction_id=txid, entry_type="wallet_credit",
        native_amount=Decimal("10.00"), native_currency="EUR",
        usd_amount=Decimal("11.00000000"), fx_rate_to_usd=Decimal("1.100000000000"),
        fx_rate_source="test-provider", fx_rate_fetched_at=NOW - timedelta(minutes=5),
        meta={},
    )
    session = FakeSession(existing)
    entry = post(session, transaction_id=txid)
    assert entry is existing
    assert not session.added
    assert session.flushes == 0


def test_reusing_key_for_different_amount_is_rejected():
    txid = uuid4()
    existing = SimpleNamespace(
        user_id="user-1", transaction_id=txid, entry_type="wallet_credit",
        native_amount=Decimal("10.00"), native_currency="EUR",
        usd_amount=Decimal("11.00000000"), fx_rate_to_usd=Decimal("1.100000000000"),
        fx_rate_source="test-provider", fx_rate_fetched_at=NOW - timedelta(minutes=5),
        meta={},
    )
    session = FakeSession(existing)
    with pytest.raises(ValueError, match="different payload"):
        post(session, transaction_id=txid, native_amount=Decimal("12.00"))


@pytest.mark.parametrize("age", [timedelta(hours=1, seconds=1), timedelta(days=1)])
def test_stale_non_usd_fx_is_rejected(age):
    with pytest.raises(ValueError, match="stale"):
        validate_fx_snapshot("EUR", quote("1.1", age=age), now=NOW)


def test_future_or_naive_fx_timestamp_is_rejected():
    future = FxSnapshot(Decimal("1.1"), "test-provider", NOW + timedelta(seconds=1))
    with pytest.raises(ValueError, match="future-dated"):
        validate_fx_snapshot("EUR", future, now=NOW)
    naive = FxSnapshot(Decimal("1.1"), "test-provider", NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="timezone-aware"):
        validate_fx_snapshot("EUR", naive, now=NOW)


def test_usd_native_snapshot_must_be_exactly_one_to_one():
    good = FxSnapshot(Decimal("1"), "native-usd", NOW)
    assert validate_fx_snapshot("USD", good, now=NOW)[0] == Decimal("1.000000000000")
    with pytest.raises(ValueError, match="equal 1"):
        validate_fx_snapshot("USD", FxSnapshot(Decimal("0.99"), "native-usd", NOW), now=NOW)
    with pytest.raises(ValueError, match="native-usd"):
        validate_fx_snapshot("USD", FxSnapshot(Decimal("1"), "external", NOW), now=NOW)


def test_invalid_amount_and_quote_are_rejected_before_session_write():
    session = FakeSession()
    with pytest.raises(ValueError, match="zero-value"):
        post(session, native_amount=Decimal("0"))
    with pytest.raises(ValueError, match="greater than zero"):
        post(session, fx_snapshot=quote("0"))
    assert not session.added
    assert session.flushes == 0
