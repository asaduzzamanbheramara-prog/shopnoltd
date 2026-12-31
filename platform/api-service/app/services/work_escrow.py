"""Trusted API-service client for payment-service Work Marketplace escrow."""
import hashlib
import os
from decimal import Decimal

import httpx
from fastapi import HTTPException

PAYMENTS = os.getenv("PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80").rstrip("/")


def _headers():
    key = os.getenv("WORK_ESCROW_INTERNAL_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "Dedicated work escrow bridge is not configured; task cannot be published or paid")
    return {"X-Work-Escrow-API-Key": key}


async def _request(path: str, payload: dict, http_client: httpx.AsyncClient | None = None):
    try:
        if http_client is not None:
            response = await http_client.post(
                f"{PAYMENTS}/api/v1/internal/work-escrow/{path}",
                headers=_headers(), json=payload, timeout=20,
            )
        else:
            async with httpx.AsyncClient(timeout=20) as fallback_client:
                response = await fallback_client.post(
                    f"{PAYMENTS}/api/v1/internal/work-escrow/{path}",
                    headers=_headers(), json=payload,
                )
    except httpx.TimeoutException as exc:
        # Includes connection-pool exhaustion: preserve a retryable 503 instead
        # of leaking an unhandled 500 during a temporary concurrency spike.
        raise HTTPException(503, "Work escrow payment service unavailable; no task status was changed") from exc
    if response.status_code >= 400:
        try:
            detail = response.json()
        except Exception:
            detail = response.text
        raise HTTPException(409, {"message": "Work escrow operation failed", "payment_error": detail})
    return response.json()


async def reserve_work_budget(work, http_client: httpx.AsyncClient | None = None):
    amount = (Decimal(str(work.reward_amount)) * Decimal(int(work.max_workers))).quantize(Decimal("0.00000001"))
    return await _request("reserve", {
        "tenant_id": work.tenant_id, "creator_id": work.creator_id,
        "work_id": work.id, "currency": work.currency, "amount": str(amount),
    }, http_client=http_client)


async def payout_work_escrow(work, recipient_id: str, amount: Decimal, idempotency_scope: str, note: str, http_client: httpx.AsyncClient | None = None):
    amount = Decimal(str(amount)).quantize(Decimal("0.00000001"))
    if amount <= 0:
        return {"status": "skipped", "amount": "0"}
    key = "work-escrow-pay:" + hashlib.sha256(f"{work.id}:{idempotency_scope}".encode()).hexdigest()
    return await _request("payout", {
        "tenant_id": work.tenant_id, "creator_id": work.creator_id,
        "work_id": work.id, "recipient_id": recipient_id,
        "currency": work.currency, "amount": str(amount),
        "idempotency_key": key, "note": note[:128],
    }, http_client=http_client)


async def release_unused_work_budget(work):
    return await _request("release-unused", {
        "tenant_id": work.tenant_id, "creator_id": work.creator_id,
        "work_id": work.id, "currency": work.currency,
    })
