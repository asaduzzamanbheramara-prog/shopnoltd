import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services.billing_client import _amount_for_usage, charge_inference


@pytest.mark.asyncio
async def test_billing_is_opt_in_by_default(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", False)
    assert await charge_inference({"sub": "user-1"}, "model-a", 100, None) is None


@pytest.mark.asyncio
async def test_enabled_billing_requires_request_id(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    with pytest.raises(HTTPException) as error:
        await charge_inference({"sub": "user-1"}, "model-a", 100, None)
    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_enabled_billing_requires_an_approved_model_price(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", "{}")
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    with pytest.raises(HTTPException) as error:
        await charge_inference(
            {"sub": "user-1"}, "unpriced-model", 100, "request-12345678"
        )
    assert error.value.status_code == 503


def test_split_input_output_pricing_uses_provider_reported_usage(monkeypatch):
    monkeypatch.setattr(
        settings,
        "ai_model_pricing_bdt_per_1m",
        '{"model-a":{"input":"100","output":"400"}}',
    )
    amount = _amount_for_usage("model-a", 1500, 1000, 500)
    assert str(amount) == "0.00030000"


def test_split_pricing_fails_closed_if_provider_usage_is_missing(monkeypatch):
    monkeypatch.setattr(
        settings,
        "ai_model_pricing_bdt_per_1m",
        '{"model-a":{"input":"100","output":"400"}}',
    )
    with pytest.raises(HTTPException) as error:
        _amount_for_usage("model-a", 1500, None, None)
    assert error.value.status_code == 503


def test_split_pricing_rejects_negative_rates(monkeypatch):
    monkeypatch.setattr(
        settings,
        "ai_model_pricing_bdt_per_1m",
        '{"model-a":{"input":"-1","output":"400"}}',
    )
    with pytest.raises(HTTPException) as error:
        _amount_for_usage("model-a", 1500, 1000, 500)
    assert error.value.status_code == 503



@pytest.mark.asyncio
async def test_enabled_billing_rejects_missing_or_zero_provider_usage(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", '{"model-a":"1"}')
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    with pytest.raises(HTTPException) as error:
        await charge_inference(
            {"sub": "user-1"},
            "model-a",
            0,
            "request-12345678",
        )
    assert error.value.status_code == 502



def test_positive_price_below_currency_precision_fails_closed(monkeypatch):
    monkeypatch.setattr(
        settings,
        "ai_model_pricing_bdt_per_1m",
        '{"model-a":{"input":"0.000001","output":"0.000001"}}',
    )
    with pytest.raises(HTTPException) as error:
        _amount_for_usage("model-a", 1, 1, 0)
    assert error.value.status_code == 503


def test_split_pricing_rejects_unreconciled_provider_totals(monkeypatch):
    monkeypatch.setattr(
        settings,
        "ai_model_pricing_bdt_per_1m",
        '{"model-a":{"input":"100","output":"400"}}',
    )
    with pytest.raises(HTTPException) as error:
        _amount_for_usage("model-a", 1600, 1000, 500)
    assert error.value.status_code == 503
