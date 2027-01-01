"""Prepaid metering for paid models: hold the worst case, call, refund the rest."""

import asyncio
import logging
from decimal import ROUND_UP, Decimal
from uuid import uuid4

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)
MILLION = Decimal(1_000_000)


class BillingError(Exception):
    def __init__(self, message: str, status_code: int = 402):
        super().__init__(message)
        self.status_code = status_code


def is_free(model) -> bool:
    return (model.capabilities or {}).get("free_tier") is True


def price_per_token(model) -> tuple[Decimal, Decimal]:
    """USD per token. Admin price wins over the provider catalog price."""
    caps = model.capabilities or {}
    try:
        admin = caps.get("billing") or {}
        if admin:
            pair = (Decimal(str(admin["input_per_1m"])) / MILLION,
                    Decimal(str(admin["output_per_1m"])) / MILLION)
        else:
            catalog = caps["pricing"]
            pair = (Decimal(str(catalog["prompt"])), Decimal(str(catalog["completion"])))
        if all(p.is_finite() and p >= 0 for p in pair) and any(p > 0 for p in pair):
            return pair
    except (KeyError, TypeError, ValueError, ArithmeticError):
        pass
    raise BillingError(f"Model '{model.model_name}' has no price configured yet.", 409)


def cost(model, input_tokens: int, output_tokens: int) -> Decimal:
    price_in, price_out = price_per_token(model)
    usd = price_in * input_tokens + price_out * output_tokens
    total = usd * Decimal(str(settings.ai_billing_markup)) * Decimal(str(settings.ai_billing_fx_rate))
    return total.quantize(Decimal("0.00000001"), rounding=ROUND_UP)


async def _wallet(user: dict, operation: str, amount: Decimal, key: str, reference: str) -> None:
    if not settings.payment_internal_api_key:
        raise BillingError("Paid models are unavailable: billing is not configured.", 503)
    body = {
        "tenant_id": user.get("tenant_id", "default"),
        "user_id": user["sub"],
        "currency": settings.ai_billing_currency,
        "amount": str(amount),
        "operation": operation,
        "idempotency_key": key,
        "reference": reference,
    }
    url = f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ad-network/wallet-operation"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                url, json=body, headers={"X-Internal-Api-Key": settings.payment_internal_api_key}
            )
    except httpx.HTTPError as exc:
        raise BillingError("Billing service is unreachable.", 503) from exc
    if response.status_code == 409 and "insufficient" in response.text:
        raise BillingError(f"Insufficient {settings.ai_billing_currency} wallet balance.")
    if not response.is_success:
        log.error("wallet %s failed: %s %s", operation, response.status_code, response.text)
        raise BillingError("Billing operation failed.", 503)


async def metered(user: dict | None, model, prompt: str, attachments: list[dict], call):
    """Run `call(max_output_tokens)` for a paid model, charging the user's wallet."""
    if not user or not user.get("sub"):
        raise BillingError("A signed-in user is required for paid models.", 401)

    max_output = settings.ai_billing_max_output_tokens
    # One token is at least one byte, so the byte length is a safe upper bound.
    input_bound = len(prompt.encode()) + 5000 * len(attachments) + 100
    hold = cost(model, input_bound, max_output)
    request_id = uuid4().hex
    reference = f"ai:{model.model_name}"[:128]

    await _wallet(user, "debit", hold, f"ai:{request_id}:hold", reference)

    async def refund(amount: Decimal) -> None:
        if amount <= 0:
            return
        try:
            await _wallet(user, "credit", amount, f"ai:{request_id}:refund", reference)
        except BillingError:
            log.exception("REFUND FAILED request=%s user=%s amount=%s", request_id, user["sub"], amount)

    try:
        result = await call(max_output)
    except BaseException:
        await asyncio.shield(refund(hold))
        raise

    if result.input_tokens or result.output_tokens:
        actual = cost(model, result.input_tokens, result.output_tokens)
        if actual > hold:
            log.warning("cost above hold request=%s actual=%s hold=%s", request_id, actual, hold)
        await refund(hold - actual)
    else:
        log.warning("no usage reported, hold kept request=%s model=%s", request_id, model.model_name)
    return result
