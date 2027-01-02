import hashlib
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from app.core.db import SessionLocal
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet, WebhookEvent
from app.providers.registry import get_provider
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
        metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        order_reference = data.get("order_id") or event.get("order_id")
        local_transaction_id = metadata.get("shopnoltd_transaction_id") if method == PaymentMethod.shopnoltd_pay else None
        if method == PaymentMethod.shopnoltd_pay and not local_transaction_id:
            return {"received": True, "warning": "missing Shopnoltd transaction metadata"}
        if not external and not order_reference and not local_transaction_id:
            return {"received": True, "warning": "missing transaction identity"}

        identity_filters = []
        if external:
            identity_filters.append(Transaction.external_id == str(external))
        if order_reference:
            identity_filters.append(Transaction.reference == str(order_reference))
        # Profess0rPay must echo the Shopnoltd-owned transaction UUID from the
        # server-verified metadata. This is the authoritative correlation key,
        # including callbacks that arrive before external_id is persisted.
        if local_transaction_id:
            try:
                identity_filters.append(Transaction.id == UUID(str(local_transaction_id)))
            except (ValueError, TypeError, AttributeError):
                return {"received": True, "warning": "invalid Shopnoltd transaction metadata"}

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
        if method == PaymentMethod.shopnoltd_pay:
            # Shopnoltd Pay is deposit-only. Require the exact tenant/user
            # ownership metadata on every callback, even when an external ID
            # happens to match a row, so an ID collision cannot credit another
            # ledger operation or tenant.
            if (
                tx.type != TxType.deposit
                or str(metadata.get("shopnoltd_tenant_id") or "") != str(tx.tenant_id)
                or str(metadata.get("shopnoltd_user_id") or "") != str(tx.user_id)
            ):
                return {"received": True, "warning": "Shopnoltd transaction ownership metadata mismatch"}
        if external:
            if tx.external_id and str(tx.external_id) != str(external):
                return {"received": True, "warning": "provider payment ID does not match transaction"}
            if not tx.external_id:
                tx.external_id = str(external)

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

        event_amount = next(
            (
                value
                for value in (
                    data.get("amount"),
                    data.get("order_amount"),
                    event.get("amount"),
                    stripe_object.get("amount"),
                )
                if value is not None
            ),
            None,
        )
        event_currency = next(
            (value for value in (data.get("currency"), event.get("currency")) if value is not None),
            None,
        )
        if method == PaymentMethod.shopnoltd_pay and status in SUCCESS_STATUSES:
            if event_amount is None or event_currency is None:
                raise HTTPException(400, "verified Shopnoltd Pay amount and currency are required")
        if event_amount is not None:
            try:
                provider_amount = Decimal(str(event_amount))
                if not provider_amount.is_finite():
                    raise InvalidOperation
                if method == PaymentMethod.stripe:
                    provider_amount = provider_amount / Decimal("100")
                if provider_amount != Decimal(str(tx.amount)):
                    raise HTTPException(400, "webhook amount does not match transaction")
            except (InvalidOperation, ValueError, TypeError):
                raise HTTPException(400, "webhook amount is invalid") from None

        if event_currency is not None and str(event_currency).upper() != str(tx.currency).upper():
            raise HTTPException(400, "webhook currency does not match transaction")

        if status in SUCCESS_STATUSES:
            tx.status = TxStatus.completed
            tx.completed_at = datetime.utcnow()
            wr = await s.execute(select(Wallet).where(Wallet.id == tx.wallet_id).with_for_update())
            w = wr.scalar_one()
            if tx.type.value == "withdrawal":
                w.balance = Decimal(str(w.balance)) - Decimal(str(tx.amount))
                w.frozen = Decimal(str(w.frozen)) - Decimal(str(tx.amount))
            else:
                w.balance = Decimal(str(w.balance)) + Decimal(str(tx.amount)) - Decimal(str(tx.fee))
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
