"""Fail-closed bridge from AI inference to Shopnoltd's canonical Payment Service.

Rates are BDT per 1,000 provider-reported total tokens. A caller-supplied
request_id is mandatory while billing is enabled so retries cannot double debit.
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


def _rates() -> dict[str, Decimal]:
    try:
        raw = json.loads(settings.ai_model_prices_bdt_per_1k or "{}")
        if not isinstance(raw, dict):
            raise ValueError("price map must be an object")
        rates: dict[str, Decimal] = {}
        for name, value in raw.items():
            rate = Decimal(str(value))
            if not rate.is_finite() or rate < 0:
                raise ValueError(f"invalid rate for {name}")
            rates[str(name)] = rate
        return rates
    except Exception as exc:
        raise HTTPException(503, "AI billing pricing configuration is invalid") from exc


async def charge_inference(
    user: dict,
    model_name: str,
    tokens: int,
    request_id: str | None = None,
) -> dict | None:
    if not settings.ai_billing_enabled:
        return None
    if not settings.payment_ai_usage_internal_api_key:
        raise HTTPException(503, "AI billing is enabled but Payment Service credentials are not configured")
    subject = str(user.get("sub") or "").strip()
    if not subject:
        raise HTTPException(403, "A verified account identity is required for paid AI usage")
    if not request_id:
        raise HTTPException(422, "request_id is required for safely metered AI usage")
    if tokens < 0:
        raise HTTPException(502, "Provider returned an invalid token count")

    rates = _rates()
    if model_name not in rates:
        raise HTTPException(503, f"No approved AI price is configured for model '{model_name}'")
    amount = (rates[model_name] * Decimal(tokens) / Decimal(1000)).quantize(
        _QUANTUM, rounding=ROUND_HALF_UP
    )
    if amount == 0:
        return {"charged": False, "amount": "0", "currency": "BDT", "tokens": tokens}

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
