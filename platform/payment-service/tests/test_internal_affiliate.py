import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import internal_affiliate
from app.api.internal_affiliate import AffiliateWalletCredit, router
from app.core.config import settings
from app.core.security import require_affiliate_payment_key
from app.models.models import AccountingLedgerEntry, Transaction
from app.services.accounting_ledger import FxSnapshot
from app.services.fx_provider import FxProviderUnavailableError


def test_affiliate_wallet_credit_is_credit_only_and_idempotent_contract():
    body = AffiliateWalletCredit(
        user_id="user-123",
        currency="usd",
        amount="0.7000",
        idempotency_key="affiliate:adgem:req:user-reward",
        reference="Affiliate reward adgem:req",
    )
    assert body.currency == "usd"
    assert body.amount > 0
    assert body.idempotency_key.startswith("affiliate:")
    assert [route.path for route in router.routes] == ["/wallet-credit"]
    with pytest.raises(ValidationError):
        AffiliateWalletCredit(
            user_id="user-123", currency="USD", amount="-1",
            idempotency_key="affiliate:invalid", reference="invalid",
        )


def test_affiliate_payment_bridge_uses_separate_secret(monkeypatch):
    monkeypatch.setattr(settings, "affiliate_internal_api_key", "test-only-affiliate-bridge-key")
    assert require_affiliate_payment_key("test-only-affiliate-bridge-key") is True
    with pytest.raises(HTTPException) as error:
        require_affiliate_payment_key("wrong-key")
    assert error.value.status_code == 403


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


def credit_body():
    return AffiliateWalletCredit(
        tenant_id="tenant-1",
        user_id="user-1",
        currency="USD",
        amount="12.50",
        idempotency_key="affiliate-credit-0001",
        reference="reward-0001",
    )


def test_new_affiliate_credit_posts_wallet_transaction_and_usd_ledger_atomically(monkeypatch):
    async def scenario():
        wallet = SimpleNamespace(id=uuid4(), balance=Decimal("20.00"))
        session = FakeSession(wallet=wallet)
        quote = FxSnapshot(Decimal("1"), "native-usd", datetime.now(timezone.utc))

        async def fake_fx(_currency):
            return quote

        monkeypatch.setattr(internal_affiliate, "fetch_fx_snapshot", fake_fx)
        result = await internal_affiliate.affiliate_wallet_credit(credit_body(), session)

        tx = next(item for item in session.added if isinstance(item, Transaction))
        ledger = next(item for item in session.added if isinstance(item, AccountingLedgerEntry))
        assert wallet.balance == Decimal("32.50")
        assert tx.id == ledger.transaction_id
        assert ledger.native_amount == Decimal("12.50")
        assert ledger.native_currency == "USD"
        assert ledger.usd_amount == Decimal("12.50000000")
        assert ledger.idempotency_key == "affiliate-wallet-credit:" + __import__("hashlib").sha256(b"affiliate-credit-0001").hexdigest()
        assert len(ledger.idempotency_key) <= 128
        assert tx.usd_amount == ledger.usd_amount
        assert session.commits == 1
        assert result["accounting_recorded"] is True
        assert result["usd_amount"] == "12.50000000"

    asyncio.run(scenario())


def test_missing_live_fx_fails_before_wallet_mutation(monkeypatch):
    async def scenario():
        wallet = SimpleNamespace(id=uuid4(), balance=Decimal("20.00"))
        session = FakeSession(wallet=wallet)

        async def unavailable(_currency):
            raise FxProviderUnavailableError("offline")

        monkeypatch.setattr(internal_affiliate, "fetch_fx_snapshot", unavailable)
        with pytest.raises(HTTPException) as error:
            await internal_affiliate.affiliate_wallet_credit(credit_body(), session)

        assert error.value.status_code == 503
        assert wallet.balance == Decimal("20.00")
        assert session.scalar_calls == 1
        assert not session.added
        assert session.commits == 0

    asyncio.run(scenario())
