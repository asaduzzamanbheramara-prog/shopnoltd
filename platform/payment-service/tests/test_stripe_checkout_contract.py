import asyncio
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import stripe

from app.api.deposits import tx_out
from app.core.config import settings
from app.models.models import PaymentMethod, TxStatus, TxType
from app.providers.stripe_provider import StripeProvider, to_minor_units


def test_stripe_minor_units_respect_zero_decimal_currencies():
    assert to_minor_units(Decimal("12.34"), "USD") == 1234
    assert to_minor_units(Decimal("125"), "JPY") == 125


def test_stripe_is_not_enabled_without_webhook_verification_secret(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_placeholder")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "")
    assert StripeProvider().enabled is False

    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test_placeholder")
    assert StripeProvider().enabled is True


def test_payment_intent_uses_provider_idempotency_key(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_placeholder")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test_placeholder")
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(id="pi_test", client_secret="pi_secret_test")

    monkeypatch.setattr(stripe.PaymentIntent, "create", fake_create)
    provider = StripeProvider()
    tx = SimpleNamespace(
        id=uuid4(),
        tenant_id="tenant-test",
        amount=Decimal("125"),
        currency="JPY",
    )

    result = asyncio.run(provider.create_deposit(tx, idempotency_key="deposit-retry-key-001"))

    assert captured["amount"] == 125
    assert captured["currency"] == "jpy"
    assert captured["idempotency_key"] == "deposit-retry-key-001"
    assert result["client_secret"] == "pi_secret_test"


def test_deposit_response_exposes_client_secret_for_authenticated_owner():
    tx = SimpleNamespace(
        id=uuid4(),
        type=TxType.deposit,
        method=PaymentMethod.stripe,
        status=TxStatus.pending,
        amount=Decimal("12.34"),
        fee=Decimal("0"),
        currency="USD",
        external_id="pi_test",
        created_at=datetime.utcnow(),
        completed_at=None,
        meta={"_client_secret": "pi_secret_test"},
    )

    response = tx_out(tx)
    assert response.client_secret == "pi_secret_test"



def test_completed_deposit_does_not_return_client_secret():
    tx = SimpleNamespace(
        id=uuid4(),
        type=TxType.deposit,
        method=PaymentMethod.stripe,
        status=TxStatus.completed,
        amount=Decimal("12.34"),
        fee=Decimal("0"),
        currency="USD",
        external_id="pi_test",
        created_at=datetime.utcnow(),
        completed_at=datetime.utcnow(),
        meta={"_client_secret": "pi_secret_test"},
    )

    response = tx_out(tx)
    assert response.client_secret is None
