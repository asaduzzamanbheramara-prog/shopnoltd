"""Direct-number payment intents and evidence submission.

Customer-submitted TxIDs are evidence only. They never credit a wallet without
an independently authorized verification result or explicit authenticated
admin review with an audit reason.
"""

import base64
import binascii
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from app.core.db import SessionLocal
from app.core.security import verify_token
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
from app.schemas.schemas import DirectPaymentVerificationIn
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token(creds.credentials)


async def require_admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    user = await verify_token(creds.credentials)
    if not ({"platform_admin", "admin"} & set(user.get("roles", []))):
        raise HTTPException(403, "admin only")
    return user


def intent_out(i: DirectPaymentIntent, account: DirectPaymentAccount | None = None):
    return {
        "id": str(i.id),
        "order_id": i.order_id,
        "provider": i.provider,
        "amount": float(i.amount),
        "currency": i.currency,
        "status": i.status,
        "expected_reference": i.expected_reference,
        "expires_at": i.expires_at.isoformat(),
        "account": (
            {
                "id": str(account.id),
                "provider": account.provider,
                "account_type": account.account_type,
                "account_number": account.account_number,
                "display_name": account.display_name,
                "currency": account.currency,
                "instructions": account.instructions,
            }
            if account
            else None
        ),
        "created_at": i.created_at.isoformat(),
    }


@router.get("/accounts")
async def accounts(provider: str | None = None, user=Depends(current_user), s: AsyncSession = Depends(db)):
    q = select(DirectPaymentAccount).where(
        DirectPaymentAccount.status == "active",
        DirectPaymentAccount.tenant_id == user.get("tenant_id", "default"),
    )
    if provider:
        q = q.where(DirectPaymentAccount.provider == provider.lower())
    rows = (await s.execute(q)).scalars().all()
    return {
        "accounts": [
            {
                "id": str(a.id),
                "provider": a.provider,
                "account_type": a.account_type,
                "account_number": a.account_number,
                "display_name": a.display_name,
                "currency": a.currency,
                "instructions": a.instructions,
            }
            for a in rows
        ]
    }


@router.post("/accounts", status_code=201)
async def create_account(body: dict, user=Depends(require_admin), s: AsyncSession = Depends(db)):
    provider = str(body.get("provider", "")).lower()
    account_type = str(body.get("account_type", "")).lower()
    number = str(body.get("account_number", "")).strip()
    currency = str(body.get("currency", "BDT")).upper()
    verification_mode = str(body.get("verification_mode", "manual")).lower()
    if provider not in {"bkash", "nagad", "rocket"} or account_type not in {"personal", "agent", "merchant"}:
        raise HTTPException(400, "provider must be bKash, Nagad or Rocket and account_type must be personal, agent or merchant")
    if not number or currency != "BDT":
        raise HTTPException(400, "account_number and BDT currency are required")
    if verification_mode not in {"manual", "authorized_feed"}:
        raise HTTPException(400, "verification_mode must be manual or authorized_feed")
    tenant_id = user.get("tenant_id", "default")
    exists = await s.scalar(
        select(DirectPaymentAccount).where(
            DirectPaymentAccount.tenant_id == tenant_id,
            DirectPaymentAccount.provider == provider,
            DirectPaymentAccount.account_number == number,
        )
    )
    if exists:
        raise HTTPException(409, "receiving account already exists")
    account = DirectPaymentAccount(
        tenant_id=tenant_id,
        provider=provider,
        account_type=account_type,
        account_number=number,
        display_name=body.get("display_name"),
        currency=currency,
        status="active",
        verification_mode=verification_mode,
        instructions=body.get("instructions"),
    )
    s.add(account)
    try:
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "receiving account already exists") from exc
    return {"id": str(account.id), "status": account.status, "verification_mode": account.verification_mode}


@router.get("/admin/submissions")
async def admin_submissions(user=Depends(require_admin), s: AsyncSession = Depends(db)):
    rows = (
        await s.execute(
            select(DirectPaymentSubmission)
            .order_by(DirectPaymentSubmission.created_at.desc())
            .limit(200)
        )
    ).scalars().all()
    extra = {
        i.id: (a.account_number, float(i.amount))
        for i, a in (await s.execute(
            select(DirectPaymentIntent, DirectPaymentAccount)
            .join(DirectPaymentAccount, DirectPaymentAccount.id == DirectPaymentIntent.account_id)
            .where(DirectPaymentIntent.id.in_([x.intent_id for x in rows]))
        )).all()
    }
    return {
        "submissions": [
            {
                "id": str(x.id),
                "intent_id": str(x.intent_id),
                "receiver_number": extra.get(x.intent_id, (None, None))[0],
                "expected_amount": extra.get(x.intent_id, (None, None))[1],
                "provider": x.provider,
                "txid": x.txid,
                "has_screenshot": bool((x.raw_evidence or {}).get("screenshot")),
                "sender_number": x.sender_number,
                "amount_claimed": float(x.amount_claimed),
                "status": x.status,
                "created_at": x.created_at.isoformat(),
                "verified_at": x.verified_at.isoformat() if x.verified_at else None,
                "verification_data": x.verification_data,
            }
            for x in rows
        ]
    }


@router.post("/intents", status_code=201)
async def create_intent(body: dict, user=Depends(current_user), s: AsyncSession = Depends(db)):
    provider = str(body.get("provider", "")).lower()
    currency = str(body.get("currency", "BDT")).upper()
    amount = Decimal(str(body.get("amount", "0")))
    if provider not in {"bkash", "nagad", "rocket"}:
        raise HTTPException(400, "direct payment supports bKash, Nagad and Rocket")
    if currency != "BDT" or amount <= 0:
        raise HTTPException(400, "direct payment currently requires a positive BDT amount")
    account_id = body.get("account_id")
    account = None
    if account_id:
        try:
            aid = uuid.UUID(account_id)
        except ValueError as exc:
            raise HTTPException(400, "invalid account_id") from exc
        account = await s.scalar(
            select(DirectPaymentAccount).where(
                DirectPaymentAccount.id == aid,
                DirectPaymentAccount.tenant_id == user.get("tenant_id", "default"),
                DirectPaymentAccount.status == "active",
            )
        )
    if not account:
        account = await s.scalar(
            select(DirectPaymentAccount)
            .where(
                DirectPaymentAccount.provider == provider,
                DirectPaymentAccount.currency == currency,
                DirectPaymentAccount.tenant_id == user.get("tenant_id", "default"),
                DirectPaymentAccount.status == "active",
            )
            .order_by(DirectPaymentAccount.created_at.asc())
        )
    if not account:
        raise HTTPException(503, "no active receiving account is configured")
    if account.provider != provider or account.currency != currency:
        raise HTTPException(400, "account/provider/currency mismatch")
    iid = uuid.uuid4()
    intent = DirectPaymentIntent(
        id=iid,
        tenant_id=user.get("tenant_id", "default"),
        user_id=user["sub"],
        order_id=body.get("order_id"),
        account_id=account.id,
        provider=provider,
        amount=amount,
        currency=currency,
        expected_reference=f"SHOPNO-{str(iid).replace('-', '')[:12].upper()}",
        status="awaiting_payment",
        expires_at=datetime.utcnow() + timedelta(hours=24),
    )
    s.add(intent)
    await s.commit()
    return intent_out(intent, account)


@router.get("/intents/{intent_id}")
async def get_intent(intent_id: str, user=Depends(current_user), s: AsyncSession = Depends(db)):
    try:
        iid = uuid.UUID(intent_id)
    except ValueError as exc:
        raise HTTPException(400, "invalid intent id") from exc
    intent = await s.scalar(
        select(DirectPaymentIntent).where(
            DirectPaymentIntent.id == iid,
            DirectPaymentIntent.tenant_id == user.get("tenant_id", "default"),
            DirectPaymentIntent.user_id == user["sub"],
        )
    )
    if not intent:
        raise HTTPException(404, "payment intent not found")
    account = await s.scalar(select(DirectPaymentAccount).where(DirectPaymentAccount.id == intent.account_id))
    return intent_out(intent, account)


@router.post("/intents/{intent_id}/submit", status_code=201)
async def submit_evidence(intent_id: str, body: dict, user=Depends(current_user), s: AsyncSession = Depends(db)):
    try:
        iid = uuid.UUID(intent_id)
    except ValueError as exc:
        raise HTTPException(400, "invalid intent id") from exc
    intent = await s.scalar(
        select(DirectPaymentIntent).where(
            DirectPaymentIntent.id == iid,
            DirectPaymentIntent.tenant_id == user.get("tenant_id", "default"),
            DirectPaymentIntent.user_id == user["sub"],
        )
    )
    if not intent:
        raise HTTPException(404, "payment intent not found")
    if intent.status not in {"awaiting_payment", "rejected"}:
        raise HTTPException(400, "payment intent is not awaiting evidence")
    if intent.status == "awaiting_payment" and datetime.utcnow() >= intent.expires_at:
        intent.status = "expired"
        await s.commit()
        raise HTTPException(400, "payment intent expired")
    txid = str(body.get("txid", "")).strip().upper()
    sender = str(body.get("sender_number", "")).strip()
    if len(txid) < 4 or len(txid) > 128:
        raise HTTPException(422, "txid is required")
    if await s.scalar(select(DirectPaymentSubmission).where(func.upper(DirectPaymentSubmission.txid) == txid)):
        raise HTTPException(409, "this TxID has already been submitted")
    screenshot = body.get("screenshot") or None
    if screenshot is not None:
        prefix = "data:image/jpeg;base64,"
        if not isinstance(screenshot, str) or len(screenshot) > 400_000 or not screenshot.startswith(prefix):
            raise HTTPException(422, "screenshot must be a JPEG under 300 KB")
        try:
            image = base64.b64decode(screenshot[len(prefix):], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(422, "screenshot is not valid") from exc
        if not image.startswith(b"\xff\xd8\xff"):
            raise HTTPException(422, "screenshot is not a JPEG")
    claimed_amount = Decimal(str(body.get("amount", intent.amount)))
    if claimed_amount <= 0:
        raise HTTPException(422, "amount must be positive")
    submission = DirectPaymentSubmission(
        intent_id=intent.id,
        provider=intent.provider,
        txid=txid,
        sender_number=sender or None,
        amount_claimed=claimed_amount,
        raw_evidence={"reference": body.get("reference"), "sender_number": sender or None, "screenshot": screenshot},
        status="submitted",
    )
    s.add(submission)
    intent.status = "submitted"
    try:
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "this provider TxID has already been submitted") from exc
    return {
        "id": str(submission.id),
        "intent_id": str(intent.id),
        "status": submission.status,
        "message": "Evidence received; independent verification is required before crediting.",
    }


@router.post("/submissions/{submission_id}/verify")
async def verify_submission(
    submission_id: str,
    body: DirectPaymentVerificationIn,
    user=Depends(require_admin),
    s: AsyncSession = Depends(db),
):
    """Perform an explicit admin-reviewed verification.

    This endpoint is intentionally not presented as automatic provider
    verification. A future authorized provider feed should call the same
    atomic crediting service after cryptographically/verifiably authenticating
    the provider transaction.
    """
    try:
        sid = uuid.UUID(submission_id)
    except ValueError as exc:
        raise HTTPException(400, "invalid submission id") from exc
    sub = await s.scalar(select(DirectPaymentSubmission).where(DirectPaymentSubmission.id == sid).with_for_update())
    if not sub:
        raise HTTPException(404, "submission not found")
    if sub.status == "verified":
        return {"ok": True, "status": "verified", "transaction_id": str(sub.transaction_id) if sub.transaction_id else None}

    if sub.status != "submitted":
        raise HTTPException(409, "only a pending submission can be approved")

    intent = await s.scalar(
        select(DirectPaymentIntent)
        .where(DirectPaymentIntent.id == sub.intent_id)
        .with_for_update()
    )
    # Submitted evidence does not expire while waiting for review.
    if not intent or intent.status == "verified":
        raise HTTPException(409, "payment intent is missing or already credited")

    txid = body.provider_transaction_id or body.txid or sub.txid
    if txid.strip().upper() != sub.txid.upper():
        raise HTTPException(400, "provider transaction ID / TxID mismatch")
    if Decimal(str(body.amount)) != Decimal(str(intent.amount)):
        raise HTTPException(400, "amount mismatch")

    account = await s.scalar(select(DirectPaymentAccount).where(DirectPaymentAccount.id == intent.account_id))
    receiver = body.receiver_number.strip()
    if not account or receiver != account.account_number:
        raise HTTPException(400, "receiver account mismatch")
    txid = sub.txid

    existing_tx = await s.scalar(
        select(Transaction).where(
            Transaction.external_id == txid,
            Transaction.method == PaymentMethod(intent.provider),
        ).with_for_update()
    )
    if existing_tx:
        if (existing_tx.meta or {}).get("direct_payment_intent_id") != str(intent.id):
            raise HTTPException(409, "provider transaction is already credited to another payment")
        sub.status = "verified"
        sub.transaction_id = existing_tx.id
        sub.verified_at = datetime.utcnow()
        sub.verification_data = {
            "mode": "admin_manual_review",
            "reviewer": user["sub"],
            "reason": body.manual_review_reason,
            "evidence": body.evidence,
        }
        intent.status = "verified"
        await s.commit()
        return {"ok": True, "status": "verified", "transaction_id": str(existing_tx.id)}

    try:
        fx_snapshot = await fetch_fx_snapshot(intent.currency)
    except (FxProviderUnavailableError, ValueError):
        raise HTTPException(503, "fresh FX snapshot is unavailable; wallet was not credited")

    wallet = await s.scalar(
        select(Wallet)
        .where(
            Wallet.tenant_id == intent.tenant_id,
            Wallet.user_id == intent.user_id,
            Wallet.currency == intent.currency,
        )
        .with_for_update()
    )
    if not wallet:
        wallet = Wallet(
            tenant_id=intent.tenant_id,
            user_id=intent.user_id,
            currency=intent.currency,
            balance=0,
        )
        s.add(wallet)
        await s.flush()

    tx = Transaction(
        tenant_id=intent.tenant_id,
        user_id=intent.user_id,
        wallet_id=wallet.id,
        type=TxType.deposit,
        method=PaymentMethod(intent.provider),
        status=TxStatus.completed,
        amount=intent.amount,
        fee=0,
        currency=intent.currency,
        external_id=txid,
        reference=intent.expected_reference,
        meta={
            "direct_payment_intent_id": str(intent.id),
            "order_id": intent.order_id,
            "verified_by": user["sub"],
            "verification_mode": "admin_manual_review",
            "manual_review_reason": body.manual_review_reason,
            "provider_evidence": body.evidence,
        },
        approved_by=user["sub"],
        completed_at=datetime.utcnow(),
    )
    wallet.balance = Decimal(str(wallet.balance)) + intent.amount
    s.add(tx)
    await s.flush()
    try:
        ledger_entry = await post_usd_ledger_entry(
            s,
            tenant_id=str(intent.tenant_id),
            user_id=str(intent.user_id),
            entry_type="direct_payment_admin_deposit",
            native_amount=intent.amount,
            native_currency=intent.currency,
            fx_snapshot=fx_snapshot,
            idempotency_key="direct-payment-verified:" + str(sub.id),
            transaction_id=tx.id,
            meta={"provider": intent.provider, "provider_txid": txid, "intent_id": str(intent.id), "reviewer": user["sub"]},
        )
        tx.usd_amount = abs(ledger_entry.usd_amount)
        tx.fx_rate_to_usd = ledger_entry.fx_rate_to_usd
        tx.fx_rate_source = ledger_entry.fx_rate_source
        tx.fx_rate_fetched_at = ledger_entry.fx_rate_fetched_at
    except ValueError as exc:
        await s.rollback()
        raise HTTPException(503, "fresh FX snapshot is invalid; wallet was not credited") from exc
    sub.status = "verified"
    sub.transaction_id = tx.id
    sub.verified_at = datetime.utcnow()
    sub.verification_data = {
        "mode": "admin_manual_review",
        "reviewer": user["sub"],
        "reason": body.manual_review_reason,
        "provider_transaction_id": txid,
        "receiver_number": receiver,
        "evidence": body.evidence,
    }
    intent.status = "verified"
    try:
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        existing_tx = await s.scalar(
            select(Transaction).where(
                Transaction.external_id == txid,
                Transaction.method == PaymentMethod(intent.provider),
            )
        )
        if existing_tx and (existing_tx.meta or {}).get("direct_payment_intent_id") == str(intent.id):
            return {"ok": True, "status": "verified", "transaction_id": str(existing_tx.id)}
        raise HTTPException(409, "provider transaction was already processed") from exc
    return {"ok": True, "status": "verified", "transaction_id": str(tx.id)}


@router.post("/submissions/{submission_id}/reject")
async def reject_submission(submission_id: str, body: dict, user=Depends(require_admin), s: AsyncSession = Depends(db)):
    reason = str(body.get("reason", "")).strip()
    if not 8 <= len(reason) <= 500:
        raise HTTPException(422, "a reason of 8 to 500 characters is required")
    try:
        sid = uuid.UUID(submission_id)
    except ValueError as exc:
        raise HTTPException(400, "invalid submission id") from exc
    sub = await s.scalar(select(DirectPaymentSubmission).where(DirectPaymentSubmission.id == sid).with_for_update())
    if not sub:
        raise HTTPException(404, "submission not found")
    if sub.status != "submitted":
        raise HTTPException(409, "only a pending submission can be rejected")
    intent = await s.scalar(select(DirectPaymentIntent).where(DirectPaymentIntent.id == sub.intent_id).with_for_update())
    sub.status = "rejected"
    sub.verified_at = datetime.utcnow()
    sub.verification_data = {"mode": "admin_manual_review", "reviewer": user["sub"], "reason": reason}
    if intent and intent.status != "verified":
        intent.status = "rejected"
    await s.commit()
    return {"ok": True, "status": "rejected"}


@router.get("/intents")
async def my_intents(user=Depends(current_user), s: AsyncSession = Depends(db)):
    intents = (await s.execute(
        select(DirectPaymentIntent)
        .where(DirectPaymentIntent.user_id == user["sub"], DirectPaymentIntent.tenant_id == user.get("tenant_id", "default"))
        .order_by(DirectPaymentIntent.created_at.desc()).limit(50)
    )).scalars().all()
    out = []
    for i in intents:
        last = await s.scalar(
            select(DirectPaymentSubmission).where(DirectPaymentSubmission.intent_id == i.id)
            .order_by(DirectPaymentSubmission.created_at.desc()).limit(1)
        )
        row = intent_out(i)
        row["txid"] = last.txid if last else None
        row["reason"] = (last.verification_data or {}).get("reason") if last and last.status == "rejected" else None
        out.append(row)
    return {"intents": out}


@router.get("/submissions/{submission_id}/screenshot")
async def submission_screenshot(submission_id: str, user=Depends(require_admin), s: AsyncSession = Depends(db)):
    try:
        sid = uuid.UUID(submission_id)
    except ValueError as exc:
        raise HTTPException(400, "invalid submission id") from exc
    sub = await s.scalar(select(DirectPaymentSubmission).where(DirectPaymentSubmission.id == sid))
    image = (sub.raw_evidence or {}).get("screenshot") if sub else None
    if not image:
        raise HTTPException(404, "no screenshot")
    return {"screenshot": image}
