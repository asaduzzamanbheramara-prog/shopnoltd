"""Signed Android/SMS relay ingestion for direct bKash/Nagad/Rocket payments."""

import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.core.config import settings
from app.core.db import SessionLocal
from app.services.accounting_ledger import post_usd_ledger_entry
from app.services.fx_provider import FxProviderUnavailableError, fetch_fx_snapshot
from app.models.models import (
    DirectPaymentAccount,
    DirectPaymentIntent,
    DirectPaymentSubmission,
    PaymentMethod,
    Transaction,
    TxStatus,
    TxType,
    Wallet,
)
from fastapi import APIRouter, Header, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()
PROVIDERS = {"bkash", "nagad", "rocket"}


def _canonical_json(body: bytes) -> bytes:
    try:
        obj = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "invalid JSON feed payload") from exc
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")


def _verify_signature(body: bytes, timestamp: str, signature: str) -> None:
    if not settings.direct_payment_feed_enabled:
        raise HTTPException(503, "direct MFS feed is disabled")
    secret = settings.direct_payment_feed_secret.strip()
    if not secret:
        raise HTTPException(503, "direct MFS feed secret is not configured")
    try:
        ts = int(timestamp)
    except ValueError as exc:
        raise HTTPException(401, "invalid feed timestamp") from exc
    if abs(int(time.time()) - ts) > settings.direct_payment_feed_max_skew_seconds:
        raise HTTPException(401, "stale feed timestamp")
    canonical = _canonical_json(body)
    message = timestamp.encode("utf-8") + b"." + canonical
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    supplied = signature.removeprefix("sha256=").strip().lower()
    if not hmac.compare_digest(expected, supplied):
        raise HTTPException(401, "invalid feed signature")


def _norm_number(value: str) -> str:
    value = "".join(ch for ch in str(value).strip() if ch.isdigit() or ch == "+")
    if value.startswith("+880"):
        return "0" + value[4:]
    if value.startswith("880") and len(value) >= 13:
        return "0" + value[3:]
    return value


def _decimal(value, field: str) -> Decimal:
    try:
        out = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise HTTPException(422, f"invalid {field}") from exc
    if out <= 0:
        raise HTTPException(422, f"{field} must be positive")
    return out


async def _credit_verified_feed(
    s: AsyncSession,
    *,
    provider: str,
    txid: str,
    amount: Decimal,
    receiver_number: str,
    sender_number: str | None,
    reference: str | None,
    occurred_at: str | None,
    raw_message: str | None,
    balance: str | None,
    source_device: str | None,
):
    method = PaymentMethod(provider)
    txid = txid.strip().upper()
    duplicate = await s.scalar(
        select(DirectPaymentSubmission)
        .where(DirectPaymentSubmission.provider == provider, func.upper(DirectPaymentSubmission.txid) == txid)
        .with_for_update()
    )
    if duplicate and duplicate.status != "submitted":
        return {
            "status": "duplicate",
            "submission_id": str(duplicate.id),
            "transaction_id": str(duplicate.transaction_id) if duplicate.transaction_id else None,
        }

    accounts = (
        await s.execute(
            select(DirectPaymentAccount).where(
                DirectPaymentAccount.provider == provider,
                DirectPaymentAccount.currency == "BDT",
                DirectPaymentAccount.status == "active",
            )
        )
    ).scalars().all()
    receiver = _norm_number(receiver_number)
    account = next((a for a in accounts if _norm_number(a.account_number) == receiver), None)
    if not account:
        raise HTTPException(400, "receiver number is not a configured active Shopnoltd account")
    if account.verification_mode != "authorized_feed":
        raise HTTPException(409, "receiving account is not enabled for authorized feed verification")

    now = datetime.utcnow()
    # Automatic credit needs the customer's TxID, the amount and the receiver to agree.
    # Without a submitted TxID nothing is credited; the relay may retry later.
    if not duplicate:
        raise HTTPException(409, "no customer has submitted this TxID yet")
    intent = await s.scalar(
        select(DirectPaymentIntent).where(DirectPaymentIntent.id == duplicate.intent_id).with_for_update()
    )
    if not intent or intent.status != "submitted" or intent.account_id != account.id or intent.amount != amount:
        raise HTTPException(409, "submitted payment does not match; left pending for admin review")
    sender = _norm_number(sender_number) if sender_number else None
    if sender and duplicate.sender_number and _norm_number(duplicate.sender_number) != sender:
        raise HTTPException(409, "sender does not match; left pending for admin review")

    try:
        fx_snapshot = await fetch_fx_snapshot("BDT")
    except (FxProviderUnavailableError, ValueError):
        raise HTTPException(503, "fresh FX snapshot is unavailable; wallet was not credited")

    wallet = await s.scalar(
        select(Wallet)
        .where(
            Wallet.tenant_id == intent.tenant_id,
            Wallet.user_id == intent.user_id,
            Wallet.currency == "BDT",
        )
        .with_for_update()
    )
    if not wallet:
        wallet = Wallet(tenant_id=intent.tenant_id, user_id=intent.user_id, currency="BDT", balance=0)
        s.add(wallet)
        await s.flush()

    tx_id = uuid.uuid4()
    tx = Transaction(
        id=tx_id,
        tenant_id=intent.tenant_id,
        user_id=intent.user_id,
        wallet_id=wallet.id,
        type=TxType.deposit,
        method=method,
        status=TxStatus.completed,
        amount=amount,
        fee=0,
        currency="BDT",
        external_id=txid,
        reference=reference or intent.expected_reference,
        meta={
            "direct_payment_intent_id": str(intent.id),
            "order_id": intent.order_id,
            "verification_mode": "signed_authorized_sms_feed",
            "receiver_account_id": str(account.id),
            "sender_number": _norm_number(sender_number) if sender_number else None,
            "occurred_at": occurred_at,
            "balance": balance,
            "source_device": source_device,
        },
        completed_at=now,
    )
    submission = duplicate
    submission.verification_data = {
        "mode": "signed_authorized_sms_feed",
        "receiver_account_id": str(account.id),
        "raw_message": raw_message,
        "source_device": source_device,
    }
    submission.status = "verified"
    submission.verified_at = now
    s.add(tx)
    await s.flush()
    submission.transaction_id = tx_id
    wallet.balance = Decimal(str(wallet.balance)) + amount
    intent.status = "verified"
    try:
        ledger_entry = await post_usd_ledger_entry(
            s,
            tenant_id=str(intent.tenant_id),
            user_id=str(intent.user_id),
            entry_type="direct_mfs_feed_deposit",
            native_amount=amount,
            native_currency="BDT",
            fx_snapshot=fx_snapshot,
            idempotency_key="direct-mfs-feed:" + hashlib.sha256(txid.encode("utf-8")).hexdigest(),
            transaction_id=tx_id,
            meta={"provider": provider, "provider_txid": txid, "intent_id": str(intent.id)},
        )
        tx.usd_amount = abs(ledger_entry.usd_amount)
        tx.fx_rate_to_usd = ledger_entry.fx_rate_to_usd
        tx.fx_rate_source = ledger_entry.fx_rate_source
        tx.fx_rate_fetched_at = ledger_entry.fx_rate_fetched_at
        await s.flush()
        await s.commit()
    except ValueError as exc:
        await s.rollback()
        raise HTTPException(503, "fresh FX snapshot is invalid; wallet was not credited") from exc
    except IntegrityError as exc:
        await s.rollback()
        duplicate = await s.scalar(
            select(DirectPaymentSubmission).where(
                DirectPaymentSubmission.provider == provider,
                DirectPaymentSubmission.txid == txid,
            )
        )
        if duplicate:
            return {
                "status": "duplicate",
                "submission_id": str(duplicate.id),
                "transaction_id": str(duplicate.transaction_id) if duplicate.transaction_id else None,
            }
        raise HTTPException(409, "direct payment feed could not be committed") from exc

    return {
        "status": "verified",
        "submission_id": str(submission.id),
        "transaction_id": str(tx_id),
        "intent_id": str(intent.id),
        "wallet_currency": wallet.currency,
        "credited_amount": str(amount),
    }


@router.post("/feed/{provider}")
async def receive_feed(
    provider: str,
    request: Request,
    x_shopno_relay_timestamp: str | None = Header(default=None),
    x_shopno_relay_signature: str | None = Header(default=None),
    x_shopno_relay_id: str | None = Header(default=None),
):
    provider = provider.lower().strip()
    if provider not in PROVIDERS:
        raise HTTPException(404, "unsupported direct MFS provider")
    if not x_shopno_relay_timestamp or not x_shopno_relay_signature:
        raise HTTPException(401, "relay signature headers are required")
    body = await request.body()
    _verify_signature(body, x_shopno_relay_timestamp, x_shopno_relay_signature)
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "invalid JSON feed payload") from exc
    if not isinstance(payload, dict):
        raise HTTPException(400, "feed payload must be an object")
    if str(payload.get("provider", provider)).lower() != provider:
        raise HTTPException(400, "provider mismatch")

    txid = str(payload.get("txid") or payload.get("trx_id") or payload.get("transaction_id") or "").strip()
    receiver = str(payload.get("receiver_number") or payload.get("to") or "").strip()
    sender = str(payload.get("sender_number") or payload.get("from") or "").strip() or None
    reference = str(payload.get("reference") or payload.get("ref") or "").strip() or None
    if not txid or len(txid) > 128:
        raise HTTPException(422, "provider transaction ID is required")
    if not receiver:
        raise HTTPException(422, "receiver_number is required")
    amount = _decimal(payload.get("amount"), "amount")
    if str(payload.get("currency", "BDT")).upper() != "BDT":
        raise HTTPException(422, "direct MFS feed only supports BDT")

    async with SessionLocal() as s:
        result = await _credit_verified_feed(
            s,
            provider=provider,
            txid=txid,
            amount=amount,
            receiver_number=receiver,
            sender_number=sender,
            reference=reference,
            occurred_at=str(payload.get("occurred_at") or payload.get("datetime") or "") or None,
            raw_message=str(payload.get("raw_message") or "") or None,
            balance=str(payload.get("balance")) if payload.get("balance") is not None else None,
            source_device=x_shopno_relay_id,
        )
    return {"received": True, **result}
