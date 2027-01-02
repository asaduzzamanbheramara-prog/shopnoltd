import asyncio
import hashlib
import hmac
import json
import time
from decimal import Decimal

import pytest

from app.core.config import settings
from app.models.models import PaymentMethod
from app.providers.registry import supported_deposit_currencies
from app.providers.shopnoltd_pay import ShopnoltdPayProvider


def _signed_headers(body: bytes, secret: str):
    timestamp = str(int(time.time()))
    digest = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {"x-pp-timestamp": timestamp, "x-pp-signature": f"sha256={digest}"}


def test_shopnoltd_pay_is_disabled_without_separate_instance_and_credentials(monkeypatch):
    monkeypatch.setattr(settings, "profess0rpay_api_url", "")
    monkeypatch.setattr(settings, "profess0rpay_api_key", "")
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", "")
    provider = ShopnoltdPayProvider()
    assert provider.enabled is False
    assert provider.display_name == "Shopnoltd Pay"


def test_shopnoltd_pay_exposes_only_bdt_deposits():
    assert supported_deposit_currencies(PaymentMethod.shopnoltd_pay) == frozenset({"BDT"})


def test_shopnoltd_pay_webhook_requires_valid_signature_and_server_verification(monkeypatch):
    secret = "test-only-webhook-secret"
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", secret)
    monkeypatch.setattr(settings, "profess0rpay_webhook_tolerance_seconds", 300)
    provider = ShopnoltdPayProvider()
    body = json.dumps({"pp_id": "pp_test_123"}).encode()

    async def verified(external_id):
        assert external_id == "pp_test_123"
        return {
            "pp_id": external_id,
            "status": "completed",
            "amount": "125.00",
            "currency": "BDT",
            "transaction_id": "TRX123",
            "metadata": {"shopnoltd_transaction_id": "local-tx"},
        }

    monkeypatch.setattr(provider, "_verify_payment", verified)
    result = asyncio.run(provider.verify_webhook(body, _signed_headers(body, secret)))
    assert result["external_id"] == "pp_test_123"
    assert result["status"] == "COMPLETED"
    assert result["amount"] == "125.00"
    assert result["currency"] == "BDT"
    assert result["data"]["metadata"]["shopnoltd_transaction_id"] == "local-tx"


def test_shopnoltd_pay_rejects_forged_webhook_before_verification(monkeypatch):
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", "test-secret")
    monkeypatch.setattr(settings, "profess0rpay_webhook_tolerance_seconds", 300)
    provider = ShopnoltdPayProvider()
    body = b'{"pp_id":"forged"}'

    async def should_not_verify(_external_id):
        pytest.fail("forged webhook must not call the payment verification API")

    monkeypatch.setattr(provider, "_verify_payment", should_not_verify)
    with pytest.raises(ValueError, match="invalid Shopnoltd Pay webhook signature"):
        asyncio.run(provider.verify_webhook(body, {
            "x-pp-timestamp": str(int(time.time())),
            "x-pp-signature": "sha256=forged",
        }))


def test_shopnoltd_pay_rejects_mismatched_server_verified_payment_id(monkeypatch):
    secret = "test-only-webhook-secret"
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", secret)
    monkeypatch.setattr(settings, "profess0rpay_webhook_tolerance_seconds", 300)
    provider = ShopnoltdPayProvider()
    body = json.dumps({"pp_id": "pp_expected"}).encode()

    async def verified(_external_id):
        return {
            "pp_id": "pp_different",
            "status": "completed",
            "amount": "125.00",
            "currency": "BDT",
        }

    monkeypatch.setattr(provider, "_verify_payment", verified)
    with pytest.raises(ValueError, match="different payment ID"):
        asyncio.run(provider.verify_webhook(body, _signed_headers(body, secret)))


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-Infinity", "0", "-1"])
def test_shopnoltd_pay_rejects_non_finite_or_non_positive_verified_amount(monkeypatch, amount):
    secret = "test-only-webhook-secret"
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", secret)
    monkeypatch.setattr(settings, "profess0rpay_webhook_tolerance_seconds", 300)
    provider = ShopnoltdPayProvider()
    body = json.dumps({"pp_id": "pp_test_amount"}).encode()

    async def verified(_external_id):
        return {
            "pp_id": "pp_test_amount",
            "status": "completed",
            "amount": amount,
            "currency": "BDT",
        }

    monkeypatch.setattr(provider, "_verify_payment", verified)
    with pytest.raises(ValueError, match="invalid verified payment amount"):
        asyncio.run(provider.verify_webhook(body, _signed_headers(body, secret)))


def test_shopnoltd_pay_rejects_non_shopnoltd_api_origin(monkeypatch):
    monkeypatch.setattr(settings, "profess0rpay_api_url", "https://attacker.example")
    monkeypatch.setattr(settings, "profess0rpay_api_key", "test-api-key")
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", "test-webhook-secret")
    provider = ShopnoltdPayProvider()
    with pytest.raises(RuntimeError, match="Shopnoltd-owned subdomain"):
        provider._url("/api/verify-payment")


def test_shopnoltd_pay_disables_malformed_port_configuration(monkeypatch):
    monkeypatch.setattr(settings, "profess0rpay_api_url", "https://pay.shopnoltd.dpdns.org:not-a-port")
    monkeypatch.setattr(settings, "profess0rpay_api_key", "test-api-key")
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", "test-webhook-secret")
    provider = ShopnoltdPayProvider()
    assert provider.enabled is False
    with pytest.raises(RuntimeError, match="Shopnoltd-owned subdomain"):
        provider._url("/api/verify-payment")


def test_shopnoltd_pay_create_deposit_matches_profess0rpay_api_contract(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4

    monkeypatch.setattr(settings, "profess0rpay_api_url", "https://pay.shopnoltd.dpdns.org")
    monkeypatch.setattr(settings, "profess0rpay_api_key", "test-api-key")
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", "test-webhook-secret")
    monkeypatch.setattr(settings, "profess0rpay_webhook_url", "https://payment-service.shopnoltd.dpdns.org/api/v1/webhooks/shopnoltd_pay")
    monkeypatch.setattr(settings, "customer_return_url_base", "https://shopnoltd.dpdns.org")
    provider = ShopnoltdPayProvider()
    transaction_id = uuid4()
    tx = SimpleNamespace(
        id=transaction_id,
        tenant_id="tenant-test",
        user_id="user-test",
        currency="BDT",
        amount=Decimal("125.50"),
    )
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "status": True,
                "pp_id": "pp_test_create",
                "checkout_url": "https://pay.shopnoltd.dpdns.org/checkout/pp_test_create",
            }

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers, json):
            captured.update(url=url, headers=headers, payload=json)
            return FakeResponse()

    monkeypatch.setattr("app.providers.shopnoltd_pay.httpx.AsyncClient", lambda **_kwargs: FakeClient())
    result = asyncio.run(provider.create_deposit(
        tx,
        return_url="https://shopnoltd.dpdns.org/checkout/complete",
        customer_name="Test Customer",
        customer_email="test@example.invalid",
        customer_phone="01700000000",
    ))

    assert captured["url"] == "https://pay.shopnoltd.dpdns.org/api/create-payment"
    assert captured["headers"]["Authorization"] == "Bearer test-api-key"
    assert captured["payload"]["amount"] == 125.5
    assert captured["payload"]["currency"] == "BDT"
    assert captured["payload"]["return_url"] == "https://shopnoltd.dpdns.org/checkout/complete"
    assert captured["payload"]["webhook_url"] == settings.profess0rpay_webhook_url
    assert captured["payload"]["metadata"] == {
        "shopnoltd_transaction_id": str(transaction_id),
        "shopnoltd_tenant_id": "tenant-test",
        "shopnoltd_user_id": "user-test",
    }
    assert result["external_id"] == "pp_test_create"
    assert result["redirect_url"] == "https://pay.shopnoltd.dpdns.org/checkout/pp_test_create"


def test_shopnoltd_pay_rejects_untrusted_checkout_host(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4

    monkeypatch.setattr(settings, "profess0rpay_api_url", "https://pay.shopnoltd.dpdns.org")
    monkeypatch.setattr(settings, "profess0rpay_api_key", "test-api-key")
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", "test-webhook-secret")
    provider = ShopnoltdPayProvider()

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "status": True,
                "pp_id": "pp_test_untrusted",
                "checkout_url": "https://attacker.example/checkout/pp_test_untrusted",
            }

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr("app.providers.shopnoltd_pay.httpx.AsyncClient", lambda **_kwargs: FakeClient())
    tx = SimpleNamespace(
        id=uuid4(), tenant_id="tenant-test", user_id="user-test",
        currency="BDT", amount=Decimal("10.00"),
    )
    with pytest.raises(RuntimeError, match="untrusted checkout URL"):
        asyncio.run(provider.create_deposit(tx))
