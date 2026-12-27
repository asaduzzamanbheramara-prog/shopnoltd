import asyncio
import hashlib
import hmac
import json
import time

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


@pytest.mark.parametrize(
    "checkout_url",
    [
        "https://user@pay.shopnoltd.dpdns.org/checkout/123",
        "https://pay.shopnoltd.dpdns.org/checkout/123#other-host",
    ],
)
def test_shopnoltd_pay_checkout_url_validation_rejects_userinfo_and_fragment(monkeypatch, checkout_url):
    from urllib.parse import urlparse

    monkeypatch.setattr(settings, "profess0rpay_api_url", "https://pay.shopnoltd.dpdns.org")
    monkeypatch.setattr(settings, "profess0rpay_api_key", "test-api-key")
    monkeypatch.setattr(settings, "profess0rpay_webhook_secret", "test-webhook-secret")
    provider = ShopnoltdPayProvider()
    checkout = urlparse(checkout_url)
    base = urlparse(provider.base_url)
    assert (
        checkout.scheme == "https"
        and checkout.hostname == base.hostname
        and checkout.port is None
        and not checkout.username
        and not checkout.password
        and not checkout.fragment
    ) is False
