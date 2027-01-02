import hashlib
import json
from datetime import datetime
from decimal import Decimal

from app.core.db import SessionLocal
from app.models.models import PaymentMethod, Transaction, TxStatus, Wallet, WebhookEvent
from app.providers.registry import get_provider
from app.services.accounting_ledger import post_usd_ledger_entry
from app.services.fx_provider import FxProviderUnavailableError, fetch_fx_snapshot
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

router = APIRouter()


SUCCESS_STATUSES = {
    "COMPLETED",
    "SUCCESS",
    "PAID",
    "CAPTURED",
    "TRADE_SUCCESS",
    "VALID",
    "VALIDATED",
}

FAILED_STATUSES = {
    "FAILED",
    "EXPIRED",
    "CANCELED",
    "CANCELLED",
}

TERMINAL_STATUSES = {
    TxStatus.completed,
    TxStatus.failed,
    TxStatus.cancelled,
}


@router.api_route("/{provider}", methods=["POST", "GET"])
async def webhook(provider: str, request: Request):
    body = await request.body()
    headers = dict(request.headers)
    if request.method == "GET":
        body = json.dumps(dict(request.query_params)).encode()
    try:
        method = PaymentMethod(provider)
    except ValueError as exc:
        raise HTTPException(400, "unknown provider") from exc

    p = get_provider(method)
    try:
        event = await p.verify_webhook(body, headers)
    except Exception as exc:
        # Provider exceptions may include signed payload fragments, request headers,
        # URLs, or credential material. Return a stable error without reflecting them.
        raise HTTPException(400, "webhook signature verification failed") from None

    async with SessionLocal() as s:
        data = event.get("data") or {}
        if not isinstance(data, dict):
            data = {}
        stripe_object = data.get("object") if isinstance(data.get("object"), dict) else {}

        external = (
            event.get("external_id")
            or event.get("paymentID")
            or event.get("prepayId")
            or data.get("prepayId")
            or data.get("transaction_id")
            or data.get("payment_transaction_id")
            or stripe_object.get("id")
        )
        order_reference = data.get("order_id") or event.get("order_id")
        if not external and not order_reference:
            return {"received": True, "warning": "missing transaction identity"}

        identity_filters = []
        if external:
            identity_filters.append(Transaction.external_id == str(external))
        if order_reference:
            identity_filters.append(Transaction.reference == str(order_reference))

        res = await s.execute(
            select(Transaction)
            .where(
                Transaction.method == method,
                or_(*identity_filters),
            )
            .with_for_update()
        )
        # External provider IDs and order references are not globally unique in
        # the current schema. Never let an ambiguous callback credit an arbitrary
        # tenant's transaction.
        matches = res.scalars().all()
        if not matches:
            return {"received": True, "warning": "tx not found"}
        if len(matches) != 1:
            return {"received": True, "warning": "ambiguous transaction identity"}
        tx = matches[0]

        supplied_event_id = event.get("event_id") or headers.get("x-webhook-event-id")
        if supplied_event_id:
            supplied_event_id = str(supplied_event_id)
            event_key = (
                supplied_event_id
                if len(supplied_event_id) <= 128
                else hashlib.sha256(supplied_event_id.encode()).hexdigest()
            )
        else:
            event_key = hashlib.sha256(body).hexdigest()

        payload_hash = hashlib.sha256(body).hexdigest()
        webhook_event = WebhookEvent(
            provider=method.value,
            event_key=event_key,
            transaction_id=tx.id,
            payload_hash=payload_hash,
            status="received",
        )
        s.add(webhook_event)
        try:
            await s.flush()
        except IntegrityError:
            await s.rollback()
            return {"received": True, "idempotent": True}

        if tx.status in TERMINAL_STATUSES:
            webhook_event.status = "ignored_terminal"
            webhook_event.processed_at = datetime.utcnow()
            await s.commit()
            return {"received": True, "idempotent": True, "status": tx.status.value}

        status = (
            event.get("status")
            or data.get("status")
            or event.get("transactionStatus")
            or event.get("event_type")
            or event.get("type")
            or ""
        ).upper()
        if status == "PAYMENT_INTENT.SUCCEEDED":
            status = "SUCCEEDED"
        elif status == "CHECKOUT.ORDER.APPROVED":
            status = "APPROVED"
        if status in {"SUCCEEDED", "CAPTURED", "COMPLETED"}:
            status = "COMPLETED"

        if method == PaymentMethod.moneybag and status in SUCCESS_STATUSES:
            verify_id = str(external or order_reference)
            try:
                verified = str(await p.get_status(verify_id)).upper()
            except Exception as exc:
                # Do not expose provider response bodies or transport diagnostics.
                raise HTTPException(502, "payment status verification unavailable") from None
            if verified not in SUCCESS_STATUSES:
                webhook_event.status = "verification_pending"
                await s.commit()
                return {"received": True, "status": "pending", "verification": verified}

        event_amount = data.get("amount") or data.get("order_amount") or event.get("amount") or stripe_object.get("amount")
        if event_amount is not None:
            provider_amount = Decimal(str(event_amount))
            if method == PaymentMethod.stripe:
                provider_amount = provider_amount / Decimal("100")
            if provider_amount != Decimal(str(tx.amount)):
                raise HTTPException(400, "webhook amount does not match transaction")

        event_currency = data.get("currency") or event.get("currency")
        if event_currency and str(event_currency).upper() != str(tx.currency).upper():
            raise HTTPException(400, "webhook currency does not match transaction")

        if status in SUCCESS_STATUSES:
            # Capture one trusted live FX snapshot before mutating wallet state.
            # Any failure aborts the entire webhook DB transaction, including the
            # newly inserted webhook event, so the provider can safely retry.
            try:
                fx_snapshot = await fetch_fx_snapshot(tx.currency)
            except (FxProviderUnavailableError, ValueError) as exc:
                raise HTTPException(503, "a fresh live USD FX quote is required to settle this payment") from None

            tx.status = TxStatus.completed
            tx.completed_at = datetime.utcnow()
            wr = await s.execute(select(Wallet).where(Wallet.id == tx.wallet_id).with_for_update())
            w = wr.scalar_one()
            if tx.type.value == "withdrawal":
                settled_native_amount = -Decimal(str(tx.amount))
                ledger_entry_type = "provider_withdrawal_settlement"
                w.balance = Decimal(str(w.balance)) - Decimal(str(tx.amount))
                w.frozen = Decimal(str(w.frozen)) - Decimal(str(tx.amount))
            else:
                settled_native_amount = Decimal(str(tx.amount)) - Decimal(str(tx.fee))
                ledger_entry_type = "provider_deposit_settlement"
                if settled_native_amount <= 0:
                    raise HTTPException(400, "payment settlement amount must be greater than its fee")
                w.balance = Decimal(str(w.balance)) + settled_native_amount

            ledger_entry = await post_usd_ledger_entry(
                s,
                tenant_id=tx.tenant_id,
                user_id=tx.user_id,
                transaction_id=tx.id,
                entry_type=ledger_entry_type,
                native_amount=settled_native_amount,
                native_currency=tx.currency,
                fx_snapshot=fx_snapshot,
                idempotency_key=f"provider-settlement:{tx.id}",
                meta={"provider": method.value, "reference": tx.reference, "source": "provider-webhook"},
            )
            tx.usd_amount = abs(ledger_entry.usd_amount)
            tx.fx_rate_to_usd = ledger_entry.fx_rate_to_usd
            tx.fx_rate_source = ledger_entry.fx_rate_source
            tx.fx_rate_fetched_at = ledger_entry.fx_rate_fetched_at
        elif status in FAILED_STATUSES:
            tx.status = TxStatus.cancelled if status in {"CANCELED", "CANCELLED"} else TxStatus.failed
            tx.completed_at = datetime.utcnow()
            if tx.type.value == "withdrawal":
                wr = await s.execute(select(Wallet).where(Wallet.id == tx.wallet_id).with_for_update())
                w = wr.scalar_one()
                w.frozen = Decimal(str(w.frozen)) - Decimal(str(tx.amount))
        else:
            webhook_event.status = "pending"
            await s.commit()
            return {"received": True, "status": "pending"}

        webhook_event.status = "processed"
        webhook_event.processed_at = datetime.utcnow()
        await s.commit()

    return {"received": True, "status": tx.status.value}
