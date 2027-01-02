import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import internal_ads
from app.api.internal_ads import AdWalletOperation, router
from app.models.models import AccountingLedgerEntry, Transaction
from app.services.accounting_ledger import FxSnapshot
from app.services.fx_provider import FxProviderUnavailableError


class FakeSession:
    def __init__(self, wallet=None, existing=None):
        self.wallet = wallet
        self.existing = existing
        self.scalar_calls = 0
        self.added = []
        self.commits = 0
        self.rollbacks = 0

    async def scalar(self, _query):
        self.scalar_calls += 1
        if self.scalar_calls == 1:
            return self.existing
        if self.scalar_calls == 2:
            return self.wallet
        return None

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        for item in self.added:
            if getattr(item, "id", None) is None:
                item.id = uuid4()

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def operation_body(operation="debit"):
    return AdWalletOperation(
        tenant_id="tenant-1",
        user_id="user-1",
        currency="USD",
        amount="12.50",
        operation=operation,
        idempotency_key="ad-wallet-operation-0001",
        reference="campaign-0001",
    )


def test_ad_wallet_operation_contract_and_route():
    body = operation_body()
    assert body.operation == "debit"
    assert [route.path for route in router.routes] == ["/wallet-operation"]
    with pytest.raises(ValidationError):
        AdWalletOperation(
            user_id="user-1", currency="USD", amount="-1", operation="debit",
            idempotency_key="ad-wallet-operation-0001", reference="campaign-0001",
        )


@pytest.mark.parametrize(
    ("operation", "start_balance", "expected_balance", "expected_ledger_amount", "entry_type"),
    [
        ("debit", Decimal("30.00"), Decimal("17.50"), Decimal("-12.50"), "ad_network_debit"),
        ("credit", Decimal("30.00"), Decimal("42.50"), Decimal("12.50"), "ad_network_credit"),
    ],
)
def test_ad_wallet_operation_posts_signed_usd_ledger_atomically(
    monkeypatch, operation, start_balance, expected_balance, expected_ledger_amount, entry_type
):
    async def scenario():
        wallet = SimpleNamespace(id=uuid4(), balance=start_balance, frozen=Decimal("0"))
        session = FakeSession(wallet=wallet)
        quote = FxSnapshot(Decimal("1"), "native-usd", datetime.now(timezone.utc))

        async def fake_fx(_currency):
            return quote

        monkeypatch.setattr(internal_ads, "fetch_fx_snapshot", fake_fx)
        result = await internal_ads.ad_wallet_operation(operation_body(operation), session)

        tx = next(item for item in session.added if isinstance(item, Transaction))
        ledger = next(item for item in session.added if isinstance(item, AccountingLedgerEntry))
        assert wallet.balance == expected_balance
        assert ledger.native_amount == expected_ledger_amount
        assert ledger.entry_type == entry_type
        assert ledger.transaction_id == tx.id
        assert tx.usd_amount == abs(ledger.usd_amount)
        assert session.commits == 1
        assert result["accounting_recorded"] is True
        assert result["duplicate"] is False

    asyncio.run(scenario())


def test_ad_debit_rejects_insufficient_available_balance_without_commit(monkeypatch):
    async def scenario():
        wallet = SimpleNamespace(id=uuid4(), balance=Decimal("10.00"), frozen=Decimal("2.00"))
        session = FakeSession(wallet=wallet)
        quote = FxSnapshot(Decimal("1"), "native-usd", datetime.now(timezone.utc))

        async def fake_fx(_currency):
            return quote

        monkeypatch.setattr(internal_ads, "fetch_fx_snapshot", fake_fx)
        with pytest.raises(HTTPException) as error:
            await internal_ads.ad_wallet_operation(operation_body("debit"), session)

        assert error.value.status_code == 409
        assert wallet.balance == Decimal("10.00")
        assert session.commits == 0
        assert not any(isinstance(item, Transaction) for item in session.added)

    asyncio.run(scenario())


def test_ad_operation_fails_closed_when_fx_unavailable(monkeypatch):
    async def scenario():
        wallet = SimpleNamespace(id=uuid4(), balance=Decimal("30.00"), frozen=Decimal("0"))
        session = FakeSession(wallet=wallet)

        async def unavailable(_currency):
            raise FxProviderUnavailableError("offline")

        monkeypatch.setattr(internal_ads, "fetch_fx_snapshot", unavailable)
        with pytest.raises(HTTPException) as error:
            await internal_ads.ad_wallet_operation(operation_body(), session)

        assert error.value.status_code == 503
        assert wallet.balance == Decimal("30.00")
        assert session.scalar_calls == 1
        assert session.commits == 0

    asyncio.run(scenario())
