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


def _model_split_rates(capabilities: dict | None) -> tuple[Decimal, Decimal] | None:
    """Read explicit per-model BDT rates saved by an administrator."""
    billing = (capabilities or {}).get("billing") or {}
    if not isinstance(billing, dict) or billing.get("enabled") is not True:
        return None
    try:
        input_rate = Decimal(str(billing["input_bdt_per_1m"]))
        output_rate = Decimal(str(billing["output_bdt_per_1m"]))
        if (
            not input_rate.is_finite()
            or not output_rate.is_finite()
            or input_rate < 0
            or output_rate < 0
        ):
            raise ValueError("rates must be finite and non-negative")
        return input_rate, output_rate
    except Exception as exc:
        raise HTTPException(503, "AI model billing rates are invalid") from exc


def _amount_for_usage(
    model_name: str,
    total_tokens: int,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    capabilities: dict | None = None,
) -> Decimal:
    model_rates = _model_split_rates(capabilities)
    if model_rates is not None:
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
        input_rate, output_rate = model_rates
        raw = (
            Decimal(prompt_tokens) * input_rate
            + Decimal(completion_tokens) * output_rate
        ) / _MILLION
    else:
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
                rates = split_prices[model_name]
                if not isinstance(rates, dict):
                    raise ValueError("model pricing must be an object")
                input_rate = Decimal(str(rates["input"]))
                output_rate = Decimal(str(rates["output"]))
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
                    raise ValueError("rates must be finite and non-negative")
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

    model_rates = _model_split_rates(capabilities)
    if model_rates is None:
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


def _estimate_prompt_tokens(prompt: str, attachments: list[dict] | None) -> int:
    """Deliberately high estimate: one token per UTF-8 byte plus framing."""
    total = len(prompt.encode()) + 256
    for item in attachments or []:
        total += len(str(item.get("text") or "").encode())
        if item.get("data"):
            total += max(4096, len(item["data"]) // 64)
    return total


class UsageMeter:
    """One request: reserve before the provider call, then settle or release."""

    def __init__(self, user: dict, request_id: str | None):
        self.user = user
        self.request_id = request_id
        self._hold: dict | None = None
        self._model: str | None = None
        self._capabilities: dict = {}

    async def _post(self, action: str, payload: dict) -> dict:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ai-usage/{action}",
                    json=payload,
                    headers={"X-Internal-Api-Key": settings.payment_ai_usage_internal_api_key},
                )
            if response.status_code == 402:
                raise HTTPException(402, "Insufficient wallet balance for this AI request")
            if response.status_code == 409:
                raise HTTPException(409, "This AI request was already started or charged")
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.exception("AI usage %s failed for model %s", action, self._model)
            raise HTTPException(503, "AI usage could not be billed; request was not completed") from exc

    async def reserve(
        self,
        model_name: str,
        capabilities: dict | None,
        prompt: str,
        attachments: list[dict] | None,
        max_tokens: int,
    ) -> None:
        """Hold the worst-case price. Raises before any provider credit is spent."""
        if not validate_model_billing(model_name, capabilities):
            return
        subject = str(self.user.get("sub") or "").strip()
        if not subject:
            raise HTTPException(403, "A verified account identity is required for paid AI usage")
        if not self.request_id:
            raise HTTPException(422, "request_id is required for safely metered AI usage")
        prompt_tokens = _estimate_prompt_tokens(prompt, attachments)
        self._capabilities = dict(capabilities or {})
        amount = _amount_for_usage(
            model_name, prompt_tokens + max_tokens, prompt_tokens, max_tokens,
            capabilities=self._capabilities,
        )
        if amount == 0:
            return
        tenant_id = str(self.user.get("tenant_id") or "default")
        stable_id = uuid5(NAMESPACE_URL, f"shopnoltd-ai:{tenant_id}:{subject}:{self.request_id}")
        hold = {
            "tenant_id": tenant_id,
            "user_id": subject,
            "currency": "BDT",
            "idempotency_key": f"ai_usage_{stable_id.hex}",
        }
        self._model = model_name
        await self._post(
            "reserve",
            {**hold, "amount": str(amount), "reference": f"ai-usage:{stable_id.hex}", "model": model_name},
        )
        self._hold = hold

    @property
    def held(self) -> bool:
        return self._hold is not None

    async def start(self) -> None:
        """Record that the provider call is about to happen. Fails closed."""
        if self._hold is not None:
            await self._post("start", self._hold)

    async def release(self, *, provider_not_billed: bool = False) -> None:
        """Release a hold only when Payment Service confirms it is closed.

        Keep the local hold on transport/authorization/conflict failures. This
        prevents fallback inference from treating an unreleased reservation as
        free capacity and preserves the request state for safe reconciliation.
        """
        hold = self._hold
        if hold is None:
            return
        try:
            result = await self._post(
                "release", {**hold, "provider_not_billed": provider_not_billed}
            )
        except HTTPException:
            logger.warning("AI usage hold %s could not be released", hold["idempotency_key"])
            return
        if result.get("status") == "cancelled":
            self._hold = None

    async def settle(
        self,
        tokens: int,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
    ) -> dict | None:
        hold = self._hold
        if hold is None:
            return None
        try:
            if tokens <= 0 or (prompt_tokens or 0) < 0 or (completion_tokens or 0) < 0:
                raise HTTPException(502, "Provider did not return valid billable token usage")
            amount = _amount_for_usage(
                self._model, tokens, prompt_tokens, completion_tokens,
                capabilities=self._capabilities,
            )
            data = await self._post(
                "settle",
                {
                    **hold,
                    "amount": str(amount),
                    "total_tokens": tokens,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                },
            )
            shortfall = Decimal(str(data.get("shortfall", "0")))
            if shortfall > 0:
                # Payment Service has already charged every available BDT and
                # closed the hold. Never return a successful AI result when the
                # provider usage could not be fully paid.
                self._hold = None
                raise HTTPException(
                    402,
                    "AI usage exceeded available wallet funds; the available amount was charged and the result was withheld",
                )
        except HTTPException:
            # Generation has already consumed provider resources. If usage is
            # missing, pricing cannot be reconciled, or settlement is temporarily
            # unavailable, retain the reservation for a safe retry/reconciliation.
            # Releasing here would let a completed provider call escape billing.
            raise
        self._hold = None
        return {
            "charged": True,
            "amount": data.get("amount"),
            "currency": "BDT",
            "tokens": tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "transaction_id": data.get("transaction_id"),
            "balance_after": data.get("balance"),
            "duplicate": bool(data.get("duplicate", False)),
        }
