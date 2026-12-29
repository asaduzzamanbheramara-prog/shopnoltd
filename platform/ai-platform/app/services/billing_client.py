"""Fail-closed bridge from AI inference to the authoritative Billing Engine.

Enable only after BILLING_ENGINE_URL, BILLING_INTERNAL_API_KEY and explicit
per-model BDT rates are configured in the AI Platform runtime environment.
Rates are BDT per 1,000 provider-reported total tokens.
"""
import json
import logging
from decimal import Decimal, ROUND_HALF_UP
from uuid import NAMESPACE_URL, uuid4, uuid5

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
        rates = {}
        for name, value in raw.items():
            rate = Decimal(str(value))
            if not rate.is_finite() or rate < 0:
                raise ValueError(f"invalid rate for {name}")
            rates[str(name)] = rate
        return rates
    except Exception as exc:
        raise HTTPException(503, "AI billing pricing configuration is invalid") from exc


async def charge_inference(user: dict, model_name: str, tokens: int, request_id: str | None = None) -> dict | None:
    """Deduct once after a successful generation; no charge when billing is disabled."""
    if not settings.ai_billing_enabled:
        return None
    if not settings.billing_engine_url or not settings.billing_internal_api_key:
        raise HTTPException(503, "AI billing is enabled but Billing Engine credentials are not configured")
    email = str(user.get("email") or "").strip().lower()
    if not email:
        raise HTTPException(403, "A verified account email is required for paid AI usage")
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
    identity = str(user.get("sub") or email)\n    stable_id = uuid5(NAMESPACE_URL, f"shopnoltd-ai:{identity}:{request_id}") if request_id else uuid4()\n    reference = f"ai_usage_{stable_id.hex}"
    payload = {
        "email": email,
        "amount": float(amount),
        "currency": "BDT",
        "reason": f"AI usage: {model_name}; total_tokens={tokens}",
        "reference": reference,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{settings.billing_engine_url.rstrip('/')}/wallet/deduct",
                json=payload,
                headers={"X-Internal-API-Key": settings.billing_internal_api_key},
            )
        if response.status_code == 402:
            raise HTTPException(402, "Insufficient wallet balance for this AI request")
        response.raise_for_status()
        data = response.json()
        return {
            "charged": True,
            "amount": str(amount),
            "currency": "BDT",
            "tokens": tokens,
            "ledger_entry_id": data.get("ledger_entry_id"),
            "balance_after": data.get("balance_after"),
            "reference": reference,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("AI usage billing failed for model %s", model_name)
        raise HTTPException(503, "AI usage could not be billed; request was not completed") from exc
