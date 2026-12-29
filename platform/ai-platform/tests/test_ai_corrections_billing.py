from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import ai_corrections
from app.core.config import settings
from app.services.adapters.base import InferenceResult


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", [ai_corrections.propose, ai_corrections.fix])
async def test_correction_routes_require_request_id_before_provider_call(monkeypatch, handler):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    called = False

    async def unexpected_run(**kwargs):
        nonlocal called
        called = True
        raise AssertionError("provider must not be called without request_id")

    monkeypatch.setattr(ai_corrections, "run_inference", unexpected_run)
    with pytest.raises(HTTPException) as error:
        await handler(
            ai_corrections.CorrectionRequest(text="sample correction"),
            user={"sub": "user-1"},
            db=object(),
        )
    assert error.value.status_code == 422
    assert called is False


@pytest.mark.asyncio
async def test_correction_route_debits_the_canonical_wallet(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    model = SimpleNamespace(
        model_name="paid-model",
        capabilities={"free_tier": False},
    )
    result = InferenceResult(
        text="corrected",
        tokens_used=12,
        raw={},
        prompt_tokens=8,
        completion_tokens=4,
    )
    captured = {}

    async def fake_run(**kwargs):
        captured["max_tokens"] = kwargs["max_tokens"]
        return result, model

    async def fake_charge(*args, **kwargs):
        captured["charge_args"] = args
        captured["charge_kwargs"] = kwargs
        return {"charged": True, "amount": "0.01", "currency": "BDT"}

    monkeypatch.setattr(ai_corrections, "run_inference", fake_run)
    monkeypatch.setattr(ai_corrections, "charge_inference", fake_charge)

    response = await ai_corrections.propose(
        ai_corrections.CorrectionRequest(
            text="sample correction",
            request_id="correction-request-123",
            max_tokens=123,
        ),
        user={"sub": "user-1"},
        db=object(),
    )

    assert response["billing"]["charged"] is True
    assert captured["max_tokens"] == 123
    assert captured["charge_args"][0] == {"sub": "user-1"}
    assert captured["charge_args"][3] == "correction-request-123"
    assert captured["charge_args"][4:] == (8, 4)
    assert captured["charge_kwargs"]["free_tier"] is False
