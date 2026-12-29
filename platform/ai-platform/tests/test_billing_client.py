import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services.billing_client import charge_inference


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
    with pytest.raises(HTTPException) as error:
        await charge_inference(
            {"sub": "user-1"}, "unpriced-model", 100, "request-12345678"
        )
    assert error.value.status_code == 503
