"""Fail-closed bridge to the canonical Shopnoltd Payment Service wallet.

Preferred pricing is model-specific BDT per 1M input/output tokens. The legacy
BDT per 1K total-token map remains supported for a controlled migration.
"""
import json
import logging
from decimal import Decimal, ROUND_HALF_UP
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import HTTPException

from app.core.config import settings

logger = logging.getLogger(__name__)
_QUANTUM = Decimal("0.00000001")
_MILLION = Decimal("1000000")
_THOUSAND = Decimal("1000")


def _object(raw: str, error: str) -> dict:
    try:
        value = json.loads(raw or "{}")
        if not isinstance(value, dict):
            raise ValueError("expected object")
        return value
    except Exception as exc:
        raise HTTPException(503, error) from exc


def _amount_for_usage(
    model_name: str,
    total_tokens: int,
    prompt_tokens: int | None,
    completion_tokens: int | None,
) -> Decimal:
    split_prices = _object(
        settings.ai_model_pricing_bdt_per_1m,
        "AI input/output pricing configuration is invalid",
    )
    if model_name in split_prices:
        if prompt_tokens is None or completion_tokens is None:
            raise HTTPException(
                503,
                f"Provider usage lacks input/output token counts for priced model '{model_name}'",
            )
        if prompt_tokens + completion_tokens != total_tokens:
            raise HTTPException(
                503,
                f"Provider token totals could not be reconciled for model '{model_name}'",
            )
        try:
            model_rates = split_prices[model_name]
            if not isinstance(model_rates, dict):
                raise ValueError("model pricing must be an object")
            input_rate = Decimal(str(model_rates["input"]))
            output_rate = Decimal(str(model_rates["output"]))
            if (
                not input_rate.is_finite()
                or not output_rate.is_finite()
                or input_rate < 0
                or output_rate < 0
            ):
                raise ValueError("rates must be finite and non-negative")
            raw = (
                Decimal(prompt_tokens) * input_rate
                + Decimal(completion_tokens) * output_rate
            ) / _MILLION
        except Exception as exc:
            raise HTTPException(503, "AI input/output pricing configuration is invalid") from exc
    else:
        legacy = _object(
            settings.ai_model_prices_bdt_per_1k,
            "AI total-token pricing configuration is invalid",
        )
        if model_name not in legacy:
            raise HTTPException(503, f"No approved AI price is configured for model '{model_name}'")
        try:
            rate = Decimal(str(legacy[model_name]))
            if not rate.is_finite() or rate < 0:
                raise ValueError("rate must be finite and non-negative")
            raw = rate * Decimal(total_tokens) / _THOUSAND
        except Exception as exc:
            raise HTTPException(503, "AI total-token pricing configuration is invalid") from exc
    rounded = raw.quantize(_QUANTUM, rounding=ROUND_HALF_UP)
    # Never silently turn a positive configured price into a free request due
    # to currency precision. Explicit zero-rate models remain intentionally free.
    if raw > 0 and rounded == 0:
        raise HTTPException(
            503,
            "Configured AI price is below the minimum billable BDT precision",
        )
    return rounded


def validate_model_billing(model_name: str, capabilities: dict | None = None) -> bool:
    """Validate billing before provider execution; return whether this model is billable."""
    free_tier = bool((capabilities or {}).get("free_tier"))
    if not settings.ai_billing_enabled:
        if free_tier:
            return False
        raise HTTPException(503, "Paid AI inference is unavailable until wallet billing is enabled")

    split_prices = _object(
        settings.ai_model_pricing_bdt_per_1m,
        "AI input/output pricing configuration is invalid",
    )
    legacy = _object(
        settings.ai_model_prices_bdt_per_1k,
        "AI total-token pricing configuration is invalid",
    )
    if model_name in split_prices:
        try:
            rates = split_prices[model_name]
            if not isinstance(rates, dict):
                raise ValueError("model pricing must be an object")
            for key in ("input", "output"):
                rate = Decimal(str(rates[key]))
                if not rate.is_finite() or rate < 0:
                    raise ValueError("rates must be finite and non-negative")
        except Exception as exc:
            raise HTTPException(503, "AI input/output pricing configuration is invalid") from exc
    elif model_name in legacy:
        try:
            rate = Decimal(str(legacy[model_name]))
            if not rate.is_finite() or rate < 0:
                raise ValueError("rate must be finite and non-negative")
        except Exception as exc:
            raise HTTPException(503, "AI total-token pricing configuration is invalid") from exc
    elif free_tier:
        return False
    else:
        raise HTTPException(503, f"No approved AI price is configured for model '{model_name}'")

    if not settings.payment_ai_usage_internal_api_key:
        raise HTTPException(503, "AI billing is enabled but Payment Service credentials are not configured")
    return True


async def charge_inference(
    user: dict,
    model_name: str,
    tokens: int,
    request_id: str | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    free_tier: bool = False,
) -> dict | None:
    if not validate_model_billing(model_name, {"free_tier": free_tier}):
        return None
    if not settings.payment_ai_usage_internal_api_key:
        raise HTTPException(503, "AI billing is enabled but Payment Service credentials are not configured")
    subject = str(user.get("sub") or "").strip()
    if not subject:
        raise HTTPException(403, "A verified account identity is required for paid AI usage")
    if not request_id:
        raise HTTPException(422, "request_id is required for safely metered AI usage")
    if (
        tokens <= 0
        or (prompt_tokens is not None and prompt_tokens < 0)
        or (completion_tokens is not None and completion_tokens < 0)
    ):
        raise HTTPException(502, "Provider did not return valid billable token usage")

    amount = _amount_for_usage(model_name, tokens, prompt_tokens, completion_tokens)
    if amount == 0:
        return {
            "charged": False,
            "amount": "0",
            "currency": "BDT",
            "tokens": tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        }

    tenant_id = str(user.get("tenant_id") or "default")
    stable_id = uuid5(NAMESPACE_URL, f"shopnoltd-ai:{tenant_id}:{subject}:{request_id}")
    reference = f"ai-usage:{stable_id.hex}"
    payload = {
        "tenant_id": tenant_id,
        "user_id": subject,
        "currency": "BDT",
        "amount": str(amount),
        "idempotency_key": f"ai_usage_{stable_id.hex}",
        "reference": reference,
        "model": model_name,
        "total_tokens": tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ai-usage/debit",
                json=payload,
                headers={"X-Internal-Api-Key": settings.payment_ai_usage_internal_api_key},
            )
        if response.status_code == 402:
            raise HTTPException(402, "Insufficient wallet balance for this AI request")
        if response.status_code == 409:
            raise HTTPException(409, "AI usage request conflicts with an existing billing record")
        response.raise_for_status()
        data = response.json()
        return {
            "charged": True,
            "amount": str(amount),
            "currency": "BDT",
            "tokens": tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "transaction_id": data.get("transaction_id"),
            "balance_after": data.get("balance"),
            "duplicate": bool(data.get("duplicate", False)),
            "reference": reference,
        }
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.exception("AI usage billing failed for model %s", model_name)
        raise HTTPException(503, "AI usage could not be billed; request was not completed") from exc
