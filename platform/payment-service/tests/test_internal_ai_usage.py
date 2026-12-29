import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.internal_ai_usage import AIUsageSettle, router
from app.core.config import settings
from app.core.security import require_ai_usage_key


def test_ai_usage_settle_contract_is_bdt_and_non_negative():
    body = AIUsageSettle(
        user_id="keycloak-subject-123",
        currency="BDT",
        amount="0.01250000",
        idempotency_key="ai_usage_1234567890123456",
        reference="ai-usage:1234567890123456",
        model="gemini-2.5-flash-lite",
        total_tokens=1250,
        prompt_tokens=1000,
        completion_tokens=250,
    )
    assert body.currency == "BDT"
    assert body.amount > 0
    assert body.total_tokens == 1250
    assert body.prompt_tokens == 1000
    assert body.completion_tokens == 250
    assert [route.path for route in router.routes] == ["/reserve", "/start", "/settle", "/release"]

    with pytest.raises(ValidationError):
        AIUsageSettle(
            user_id="user-123", currency="USD", amount="1",
            idempotency_key="ai_usage_1234567890",
            reference="ai-usage:invalid", model="test-model", total_tokens=1,
        )
    with pytest.raises(ValidationError):
        AIUsageSettle(
            user_id="user-123", currency="BDT", amount="-1",
            idempotency_key="ai_usage_1234567890",
            reference="ai-usage:invalid", model="test-model", total_tokens=1,
        )


def test_ai_usage_bridge_uses_its_own_secret(monkeypatch):
    monkeypatch.setattr(settings, "ai_usage_internal_api_key", "test-only-ai-usage-key")
    assert require_ai_usage_key("test-only-ai-usage-key") is True
    with pytest.raises(HTTPException) as error:
        require_ai_usage_key("wrong-key")
    assert error.value.status_code == 403



def test_ai_usage_rejects_inconsistent_token_totals():
    with pytest.raises(ValidationError):
        AIUsageSettle(
            user_id="keycloak-subject-123",
            currency="BDT",
            amount="0.01250000",
            idempotency_key="ai_usage_1234567890123456",
            reference="ai-usage:1234567890123456",
            model="gemini-2.5-flash-lite",
            total_tokens=1200,
            prompt_tokens=1000,
            completion_tokens=250,
        )



def test_ai_usage_requires_both_split_counts_or_neither():
    with pytest.raises(ValidationError):
        AIUsageSettle(
            user_id="keycloak-subject-123",
            currency="BDT",
            amount="0.01250000",
            idempotency_key="ai_usage_1234567890123456",
            reference="ai-usage:invalid",
            model="test-model",
            total_tokens=100,
            prompt_tokens=100,
        )


def test_ai_usage_rejects_zero_total_tokens():
    with pytest.raises(ValidationError):
        AIUsageSettle(
            user_id="keycloak-subject-123",
            currency="BDT",
            amount="0.01250000",
            idempotency_key="ai_usage_1234567890123456",
            reference="ai-usage:invalid",
            model="test-model",
            total_tokens=0,
        )
