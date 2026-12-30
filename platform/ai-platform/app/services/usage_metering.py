"""Server-side AI usage pricing, preauthorization and settlement.

All user identity comes from the verified bearer token. Client-supplied prices,
token counts, wallet balances and user IDs are never trusted.
"""
from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal, ROUND_UP

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import AIModel, AIModelPricing, AIUsageEvent
from app.db.session import AsyncSessionLocal
from app.services.model_router import run_inference

USD_QUANTUM = Decimal("0.00000001")


def _usd_amount(input_tokens: int, output_tokens: int, input_rate: int, output_rate: int) -> Decimal:
    micros = (
        Decimal(input_tokens) * Decimal(input_rate)
        + Decimal(output_tokens) * Decimal(output_rate)
    ) / Decimal("1000000000000")
    return micros.quantize(USD_QUANTUM, rounding=ROUND_UP)


def _usd_charge(input_tokens: int, output_tokens: int, pricing: AIModelPricing) -> Decimal:
    return _usd_amount(
        input_tokens, output_tokens,
        pricing.input_rate_microusd_per_million,
        pricing.output_rate_microusd_per_million,
    )


def _user_id(user: dict) -> str:
    subject = str(user.get("sub") or "").strip()
    if not subject:
        raise HTTPException(401, "Authenticated account has no stable subject identifier")
    return subject


async def _payment_call(path: str, payload: dict) -> dict:
    if not settings.payment_service_url or not settings.ai_usage_internal_api_key:
        raise HTTPException(503, "Paid AI billing is not configured; contact the platform administrator")
    headers = {"X-AI-Usage-API-Key": settings.ai_usage_internal_api_key}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ai-usage/{path}",
                json=payload,
                headers=headers,
            )
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        raise HTTPException(503, "Wallet billing service is unavailable; paid inference is blocked") from exc
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", "Wallet authorization failed")
        except Exception:
            detail = "Wallet authorization failed"
        raise HTTPException(response.status_code if response.status_code in {402, 409, 422, 503} else 503, detail)
    return response.json()


async def execute_metered_inference(
    *,
    db: AsyncSession,
    user: dict,
    prompt: str,
    model_name: str | None,
    model_id,
    attachments: list | None,
    history: list | None,
    max_tokens: int,
    idempotency_key: str | None,
):
    user_id = _user_id(user)
    if not idempotency_key:
        idempotency_key = str(uuid.uuid4())
    if len(idempotency_key) > 128:
        raise HTTPException(422, "idempotency_key must be at most 128 characters")

    existing_event = await db.scalar(select(AIUsageEvent).where(
        AIUsageEvent.user_id == user_id,
        AIUsageEvent.request_id == str(idempotency_key),
    ))
    if existing_event:
        raise HTTPException(409, "This AI request idempotency key has already been used")

    # Resolve the exact model before reserving funds. Metered requests never
    # silently fall back to another model with a different price.
    from app.services.model_router import _resolve_model
    model, provider = await _resolve_model(db, model_name, model_id)
    pricing = await db.scalar(
        select(AIModelPricing).where(
            AIModelPricing.model_id == model.id,
            AIModelPricing.is_active.is_(True),
        )
    )
    if pricing is None and (model.capabilities or {}).get("free_tier") is True:
        # The existing admin-controlled free_tier flag is only set after the
        # exact provider/model free quota has been verified. Keep those models
        # available at $0 without inventing any paid rate.
        pricing = AIModelPricing(
            model_id=model.id,
            input_rate_microusd_per_million=0,
            output_rate_microusd_per_million=0,
            is_free=True,
            is_active=True,
            max_input_tokens=32768,
            max_output_tokens=4096,
        )
        db.add(pricing)
        try:
            await db.commit()
        except Exception:
            await db.rollback()
            pricing = await db.scalar(select(AIModelPricing).where(
                AIModelPricing.model_id == model.id,
                AIModelPricing.is_active.is_(True),
            ))
    if pricing is None:
        raise HTTPException(503, f"Pricing is not configured for model '{model.model_name}'")

    if max_tokens > pricing.max_output_tokens:
        raise HTTPException(422, "max_tokens exceeds this model's configured billing limit")

    if pricing.is_free:
        if pricing.input_rate_microusd_per_million != 0 or pricing.output_rate_microusd_per_million != 0:
            raise HTTPException(503, "Invalid free-model pricing configuration")
        reservation = None
    else:
        if pricing.input_rate_microusd_per_million <= 0 and pricing.output_rate_microusd_per_million <= 0:
            raise HTTPException(503, "Paid model pricing must include a positive token rate")
        reserve_amount = _usd_charge(pricing.max_input_tokens, max_tokens, pricing)
        if reserve_amount <= 0:
            raise HTTPException(503, "Unable to calculate a safe AI usage reservation")
        wallet_key = "ai-usage:" + hashlib.sha256(f"{user_id}:{idempotency_key}".encode()).hexdigest()
        reservation = await _payment_call("reserve", {
            "tenant_id": str(user.get("tenant_id") or "default"),
            "user_id": user_id,
            "currency": "USD",
            "amount": str(reserve_amount),
            "idempotency_key": wallet_key,
            "reference": wallet_key,
            "metadata": {"model_id": str(model.id), "model_name": model.model_name},
        })
        if reservation.get("duplicate") or reservation.get("status") != "processing":
            raise HTTPException(409, "This AI request ID is already in use; submit a new request ID")

    request_id = str(idempotency_key)
    try:
        result, resolved_model = await run_inference(
            db=db,
            prompt=prompt,
            model_id=model.id,
            attachments=attachments,
            history=history,
            max_tokens=max_tokens,
        )
        input_tokens = int(getattr(result, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(result, "completion_tokens", 0) or 0)
        if input_tokens <= 0 or output_tokens < 0:
            raise HTTPException(502, "Provider did not return billable token usage; no charge was made")
        if input_tokens > pricing.max_input_tokens or output_tokens > min(max_tokens, pricing.max_output_tokens):
            raise HTTPException(502, "Provider usage exceeded the configured preauthorization limits; no charge was made")

        charge = Decimal("0.00000000") if pricing.is_free else _usd_charge(input_tokens, output_tokens, pricing)
        provider_cost = None
        if pricing.provider_input_rate_microusd_per_million or pricing.provider_output_rate_microusd_per_million:
            provider_cost = _usd_amount(
                input_tokens, output_tokens,
                pricing.provider_input_rate_microusd_per_million,
                pricing.provider_output_rate_microusd_per_million,
            )

        # Persist the usage event before cross-service settlement. If the wallet
        # call or final status update fails, admins can reconcile this durable row.
        event = AIUsageEvent(
            user_id=user_id,
            request_id=request_id,
            model_id=resolved_model.id,
            model_name=resolved_model.model_name,
            provider_name=provider.name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            currency="USD",
            charged_amount=charge,
            provider_cost_amount=provider_cost,
            status="free" if pricing.is_free else "pending_settlement",
            metadata_json={"is_free": pricing.is_free, "reservation_id": reservation["reservation_id"] if reservation else None},
        )
        db.add(event)
        await db.commit()

        if reservation:
            await _payment_call("settle", {
                "tenant_id": str(user.get("tenant_id") or "default"),
                "user_id": user_id,
                "currency": "USD",
                "reservation_id": reservation["reservation_id"],
                "amount": str(charge),
                "idempotency_key": wallet_key,
                "reference": wallet_key,
                "metadata": {
                    "model_id": str(resolved_model.id),
                    "model_name": resolved_model.model_name,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                },
            })
            event.status = "settled"
            await db.commit()

        return result, resolved_model, {
            "request_id": request_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "charged_amount": str(charge),
            "currency": "USD",
            "billing_status": "free" if pricing.is_free else "settled",
        }
    except Exception:
        await db.rollback()
        if reservation:
            released = False
            try:
                await _payment_call("release", {
                    "tenant_id": str(user.get("tenant_id") or "default"),
                    "user_id": user_id,
                    "currency": "USD",
                    "reservation_id": reservation["reservation_id"],
                    "idempotency_key": wallet_key,
                })
                released = True
            except Exception:
                # The reservation remains frozen for reconciliation rather than
                # risking an unsafe balance adjustment.
                pass
            try:
                pending_event = await db.scalar(select(AIUsageEvent).where(
                    AIUsageEvent.user_id == user_id,
                    AIUsageEvent.request_id == request_id,
                ))
                if pending_event and pending_event.status == "pending_settlement":
                    pending_event.status = "released" if released else "reconciliation_required"
                    await db.commit()
            except Exception:
                await db.rollback()
        raise
