import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services.billing_client import UsageMeter, _amount_for_usage
from app.services.model_router import ProviderInferenceError, _generate


@pytest.mark.asyncio
async def test_paid_billing_is_fail_closed_by_default(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", False)
    with pytest.raises(HTTPException) as error:
        await UsageMeter({"sub": "user-1"}, None).reserve("model-a", {}, "hi", [], 10)
    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_enabled_billing_requires_request_id(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", '{"model-a":"1"}')
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    with pytest.raises(HTTPException) as error:
        await UsageMeter({"sub": "user-1"}, None).reserve("model-a", {}, "hi", [], 10)
    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_enabled_billing_requires_an_approved_model_price(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", "{}")
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    with pytest.raises(HTTPException) as error:
        await UsageMeter({"sub": "user-1"}, "request-12345678").reserve("unpriced-model", {}, "hi", [], 10)
    assert error.value.status_code == 503


def test_split_input_output_pricing_uses_provider_reported_usage(monkeypatch):
    monkeypatch.setattr(
        settings,
        "ai_model_pricing_bdt_per_1m",
        '{"model-a":{"input":"100","output":"400"}}',
    )
    amount = _amount_for_usage("model-a", 1500, 1000, 500)
    assert str(amount) == "0.30000000"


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
    meter = UsageMeter({"sub": "user-1"}, "request-12345678")
    calls = []

    async def fake_post(action, payload):
        calls.append(action)
        return {}

    monkeypatch.setattr(meter, "_post", fake_post)
    await meter.reserve("model-a", {}, "hi", [], 10)
    with pytest.raises(HTTPException) as error:
        await meter.settle(0)
    assert error.value.status_code == 502
    assert calls == ["reserve"]
    assert meter._hold is not None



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



def test_paid_models_are_blocked_before_generation_when_billing_is_disabled(monkeypatch):
    from app.services.billing_client import validate_model_billing
    monkeypatch.setattr(settings, "ai_billing_enabled", False)
    with pytest.raises(HTTPException) as error:
        validate_model_billing("paid-model", {"free_tier": False})
    assert error.value.status_code == 503


def test_verified_free_tier_model_remains_available_when_billing_is_disabled(monkeypatch):
    from app.services.billing_client import validate_model_billing
    monkeypatch.setattr(settings, "ai_billing_enabled", False)
    assert validate_model_billing("free-model", {"free_tier": True}) is False


def test_paid_model_requires_exact_price_before_provider_execution(monkeypatch):
    from app.services.billing_client import validate_model_billing
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", "{}")
    with pytest.raises(HTTPException) as error:
        validate_model_billing("unpriced-model", {"free_tier": False})
    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_reserve_holds_worst_case_and_settle_charges_actual(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", '{"model-a":{"input":"100","output":"400"}}')
    meter = UsageMeter({"sub": "user-1"}, "request-12345678")
    sent = {}

    async def fake_post(action, payload):
        sent[action] = payload
        return {"amount": payload.get("amount")}

    monkeypatch.setattr(meter, "_post", fake_post)
    await meter.reserve("model-a", {}, "hello", [], 500)
    receipt = await meter.settle(30, 10, 20)
    assert float(sent["reserve"]["amount"]) > float(sent["settle"]["amount"])
    assert receipt["charged"] is True
    await meter.release()
    assert "release" not in sent


@pytest.mark.asyncio
@pytest.mark.parametrize("failure,released", [
    (RuntimeError("boom"), False),
    (asyncio.CancelledError(), False),
    (httpx.ReadTimeout("slow"), False),
    (httpx.ConnectError("down"), True),
])
async def test_hold_released_only_if_provider_cannot_have_billed(failure, released):
    events = []

    class Meter:
        held = True

        async def reserve(self, *args):
            events.append("reserve")

        async def start(self):
            events.append("start")

        async def release(self, **kwargs):
            events.append("release")
            self.held = False

    class Adapter:
        async def generate(self, *args, **kwargs):
            events.append("generate")
            raise failure

    model = SimpleNamespace(model_name="m", capabilities={})
    if isinstance(failure, asyncio.CancelledError):
        expected = asyncio.CancelledError
    else:
        expected = ProviderInferenceError if released else HTTPException
    with pytest.raises(expected):
        await _generate(model, SimpleNamespace(name="p"), Adapter(), "hi", [], meter=Meter())
    assert events == ["reserve", "start", "generate"] + (["release"] if released else [])


@pytest.mark.asyncio
async def test_settle_withholds_result_when_wallet_cannot_cover_actual_usage(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", '{"model-a":{"input":"100","output":"400"}}')
    meter = UsageMeter({"sub": "user-1"}, "request-overage-123")
    calls = []

    async def fake_post(action, payload):
        calls.append(action)
        if action == "reserve":
            return {"amount": payload["amount"], "shortfall": "0"}
        return {"amount": "0.10", "shortfall": "0.05"}

    monkeypatch.setattr(meter, "_post", fake_post)
    await meter.reserve("model-a", {}, "hello", [], 500)
    with pytest.raises(HTTPException) as error:
        await meter.settle(1000, 500, 500)
    assert error.value.status_code == 402
    assert calls == ["reserve", "settle"]
    assert meter._hold is None


@pytest.mark.asyncio
async def test_release_retains_hold_when_payment_service_does_not_confirm_closure(monkeypatch):
    meter = UsageMeter({"sub": "user-1"}, "request-release-123")
    meter._hold = {"idempotency_key": "ai_usage_test"}

    async def failed_post(action, payload):
        assert action == "release"
        raise HTTPException(503, "payment service unavailable")

    monkeypatch.setattr(meter, "_post", failed_post)
    await meter.release(provider_not_billed=True)
    assert meter.held is True


@pytest.mark.asyncio
async def test_release_clears_hold_only_after_payment_service_confirms_cancelled(monkeypatch):
    meter = UsageMeter({"sub": "user-1"}, "request-release-456")
    meter._hold = {"idempotency_key": "ai_usage_test"}

    async def successful_post(action, payload):
        assert action == "release"
        return {"status": "cancelled"}

    monkeypatch.setattr(meter, "_post", successful_post)
    await meter.release(provider_not_billed=True)
    assert meter.held is False


def test_model_specific_admin_rates_override_environment_prices(monkeypatch):
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", "{}")
    capabilities = {"billing": {"enabled": True, "input_bdt_per_1m": "100", "output_bdt_per_1m": "400"}}
    amount = _amount_for_usage("model-a", 1500, 1000, 500, capabilities=capabilities)
    assert str(amount) == "0.30000000"


def test_model_specific_admin_rates_fail_closed_when_invalid():
    capabilities = {"billing": {"enabled": True, "input_bdt_per_1m": "-1", "output_bdt_per_1m": "400"}}
    with pytest.raises(HTTPException) as error:
        _amount_for_usage("model-a", 1500, 1000, 500, capabilities=capabilities)
    assert error.value.status_code == 503


def test_model_specific_admin_rates_validate_without_global_price_map(monkeypatch):
    from app.services.billing_client import validate_model_billing
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", "{}")
    capabilities = {"billing": {"enabled": True, "input_bdt_per_1m": "100", "output_bdt_per_1m": "400"}}
    assert validate_model_billing("model-a", capabilities) is True


@pytest.mark.asyncio
async def test_usage_meter_uses_admin_model_rates_for_reserve_and_settlement(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    monkeypatch.setattr(settings, "payment_ai_usage_internal_api_key", "test-only")
    monkeypatch.setattr(settings, "ai_model_pricing_bdt_per_1m", "{}")
    monkeypatch.setattr(settings, "ai_model_prices_bdt_per_1k", "{}")
    meter = UsageMeter({"sub": "user-1"}, "request-model-rate-123")
    capabilities = {"billing": {"enabled": True, "input_bdt_per_1m": "100", "output_bdt_per_1m": "400"}}
    sent = {}

    async def fake_post(action, payload):
        sent[action] = payload
        return {"status": "completed" if action == "settle" else "processing", "amount": payload.get("amount"), "shortfall": "0"}

    monkeypatch.setattr(meter, "_post", fake_post)
    await meter.reserve("model-a", capabilities, "hello", [], 500)
    receipt = await meter.settle(30, 10, 20)
    assert sent["reserve"]["amount"] == "0.22610000"
    assert sent["settle"]["amount"] == "0.00900000"
    assert receipt["charged"] is True
