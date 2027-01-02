from decimal import Decimal

from app.core.db import SessionLocal
from app.core.security import verify_token
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet
from app.services.accounting_ledger import post_usd_ledger_entry
from app.services.fx_provider import FxProviderUnavailableError, fetch_fx_snapshot
from app.schemas.schemas import TransferIn, TxOut
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()
bearer = HTTPBearer()


def _validate_existing_transfer(existing, body: "TransferIn", currency: str, amount: Decimal) -> None:
    """Reject reuse of one idempotency key for a different transfer payload."""
    meta = existing.meta or {}
    existing_amount = abs(Decimal(str(existing.amount)))
    if (
        meta.get("to") != body.to_user_id
        or str(existing.currency).upper() != currency
        or existing_amount != amount
        or meta.get("note") != body.note
    ):
        raise HTTPException(409, "Idempotency key was already used for a different transfer")


async def db():
    async with SessionLocal() as s:
        yield s


async def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token(creds.credentials)


@router.post("", response_model=TxOut, status_code=201)
async def internal_transfer(body: TransferIn, user=Depends(current_user), s: AsyncSession = Depends(db)):
    if body.to_user_id == user["sub"]:
        raise HTTPException(400, "cannot transfer to the same user")

    currency = body.currency.upper().strip()
    amount = Decimal(str(body.amount))
    if len(currency) < 3 or len(currency) > 8:
        raise HTTPException(400, "invalid currency code")
    if amount <= 0:
        raise HTTPException(400, "amount must be greater than zero")

    tenant_id = str(user.get("tenant_id", "default"))
    reference = f"transfer:{body.idempotency_key}"
    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == tenant_id,
            Transaction.user_id == user["sub"],
            Transaction.type == TxType.transfer,
            Transaction.reference == reference,
            Transaction.status == TxStatus.completed,
        )
    )
    if existing:
        _validate_existing_transfer(existing, body, currency, amount)
        return TxOut(
            id=str(existing.id), type=existing.type, method=existing.method, status=existing.status,
            amount=float(existing.amount), fee=float(existing.fee), currency=existing.currency,
            reference=existing.reference, created_at=existing.created_at.isoformat(),
            completed_at=existing.completed_at.isoformat() if existing.completed_at else None,
        )

    try:
        fx_snapshot = await fetch_fx_snapshot(currency)
    except (FxProviderUnavailableError, ValueError) as exc:
        raise HTTPException(503, "a fresh live USD FX quote is required to transfer funds") from exc

    users = sorted([user["sub"], body.to_user_id])
    wallets = {}
    for uid in users:
        wallet = await s.scalar(
            select(Wallet).where(
                Wallet.tenant_id == tenant_id,
                Wallet.user_id == uid,
                Wallet.currency == currency,
            ).with_for_update()
        )
        if not wallet:
            if uid != body.to_user_id:
                raise HTTPException(404, "source wallet not found")
            wallet = Wallet(
                tenant_id=tenant_id,
                user_id=uid,
                currency=currency,
                balance=0,
            )
            s.add(wallet)
            await s.flush()
        wallets[uid] = wallet

    # Re-check idempotency after acquiring wallet locks so concurrent retries
    # using the same key cannot create two money movements.
    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == tenant_id,
            Transaction.user_id == user["sub"],
            Transaction.type == TxType.transfer,
            Transaction.reference == reference,
            Transaction.status == TxStatus.completed,
        )
    )
    if existing:
        _validate_existing_transfer(existing, body, currency, amount)
        await s.rollback()
        return TxOut(
            id=str(existing.id), type=existing.type, method=existing.method, status=existing.status,
            amount=float(existing.amount), fee=float(existing.fee), currency=existing.currency,
            reference=existing.reference, created_at=existing.created_at.isoformat(),
            completed_at=existing.completed_at.isoformat() if existing.completed_at else None,
        )

    src = wallets[user["sub"]]
    dst = wallets[body.to_user_id]
    available = Decimal(str(src.balance)) - Decimal(str(src.frozen))
    if available < amount:
        raise HTTPException(400, "insufficient available funds")

    src.balance = Decimal(str(src.balance)) - amount
    dst.balance = Decimal(str(dst.balance)) + amount
    src_tx = Transaction(
        tenant_id=tenant_id, user_id=user["sub"], wallet_id=src.id,
        type=TxType.transfer, method=PaymentMethod.transfer, status=TxStatus.completed,
        amount=-amount, currency=currency, fee=0, reference=reference,
        meta={"to": body.to_user_id, "note": body.note, "idempotency_key": body.idempotency_key},
    )
    dst_tx = Transaction(
        tenant_id=tenant_id, user_id=body.to_user_id, wallet_id=dst.id,
        type=TxType.transfer, method=PaymentMethod.transfer, status=TxStatus.completed,
        amount=amount, currency=currency, fee=0, reference=reference,
        meta={"from": user["sub"], "note": body.note, "idempotency_key": body.idempotency_key},
    )
    s.add_all([src_tx, dst_tx])
    try:
        await s.flush()
        debit_entry = await post_usd_ledger_entry(
            s,
            tenant_id=tenant_id,
            user_id=user["sub"],
            entry_type="internal_transfer_debit",
            native_amount=-amount,
            native_currency=currency,
            fx_snapshot=fx_snapshot,
            idempotency_key=f"transfer:{src_tx.id}:debit",
            transaction_id=src_tx.id,
            meta={"to": body.to_user_id, "reference": reference},
        )
        credit_entry = await post_usd_ledger_entry(
            s,
            tenant_id=tenant_id,
            user_id=body.to_user_id,
            entry_type="internal_transfer_credit",
            native_amount=amount,
            native_currency=currency,
            fx_snapshot=fx_snapshot,
            idempotency_key=f"transfer:{dst_tx.id}:credit",
            transaction_id=dst_tx.id,
            meta={"from": user["sub"], "reference": reference},
        )
        src_tx.usd_amount = abs(debit_entry.usd_amount)
        dst_tx.usd_amount = abs(credit_entry.usd_amount)
        for tx in (src_tx, dst_tx):
            tx.fx_rate_to_usd = fx_snapshot.rate_to_usd
            tx.fx_rate_source = fx_snapshot.source
            tx.fx_rate_fetched_at = fx_snapshot.fetched_at
        await s.commit()
    except IntegrityError:
        await s.rollback()
        existing = await s.scalar(
            select(Transaction).where(
                Transaction.tenant_id == tenant_id,
                Transaction.user_id == user["sub"],
                Transaction.type == TxType.transfer,
                Transaction.reference == reference,
                Transaction.status == TxStatus.completed,
            )
        )
        if not existing:
            raise
        _validate_existing_transfer(existing, body, currency, amount)
        return TxOut(
            id=str(existing.id), type=existing.type, method=existing.method, status=existing.status,
            amount=float(existing.amount), fee=float(existing.fee), currency=existing.currency,
            reference=existing.reference, created_at=existing.created_at.isoformat(),
            completed_at=existing.completed_at.isoformat() if existing.completed_at else None,
        )

    return TxOut(
        id=str(src_tx.id), type=src_tx.type, method=src_tx.method, status=src_tx.status,
        amount=float(src_tx.amount), fee=0, currency=src_tx.currency, reference=src_tx.reference,
        created_at=src_tx.created_at.isoformat(), completed_at=src_tx.created_at.isoformat(),
    )
