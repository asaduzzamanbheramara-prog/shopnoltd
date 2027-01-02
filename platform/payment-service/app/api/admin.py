import uuid
from datetime import datetime
from decimal import Decimal

from app.core.db import SessionLocal
from app.core.security import verify_token
from app.models.models import Transaction, TxStatus, Wallet
from app.services.accounting_ledger import post_usd_ledger_entry
from app.services.fx_provider import FxProviderUnavailableError, fetch_fx_snapshot
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def require_admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    user = await verify_token(creds.credentials)
    roles = user.get("roles", [])
    if "platform_admin" not in roles and "admin" not in roles:
        raise HTTPException(403, "admin only")
    return user


@router.get("/pending")
async def pending(user=Depends(require_admin), s: AsyncSession = Depends(db)):
    res = await s.execute(
        select(Transaction).where(
            Transaction.status.in_([TxStatus.requires_approval, TxStatus.pending])
        )
    )
    return [
        {
            "id": str(t.id),
            "type": t.type.value,
            "method": t.method.value,
            "amount": float(t.amount),
            "currency": t.currency,
            "created_at": t.created_at.isoformat(),
        }
        for t in res.scalars().all()
    ]


@router.post("/approve/{tx_id}")
async def approve(tx_id: str, user=Depends(require_admin), s: AsyncSession = Depends(db)):
    try:
        transaction_id = uuid.UUID(tx_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise HTTPException(400, "invalid transaction id") from exc

    res = await s.execute(
        select(Transaction).where(Transaction.id == transaction_id).with_for_update()
    )
    tx = res.scalar_one_or_none()
    if not tx:
        raise HTTPException(404, "tx not found")
    if tx.status not in (TxStatus.requires_approval, TxStatus.pending):
        raise HTTPException(400, "tx not pending approval")
    fx_snapshot = None
    if tx.type.value in ("deposit", "withdrawal"):
        try:
            fx_snapshot = await fetch_fx_snapshot(tx.currency)
        except (FxProviderUnavailableError, ValueError):
            raise HTTPException(503, "a fresh live USD FX quote is required to approve this payment")

    wr = await s.execute(select(Wallet).where(Wallet.id == tx.wallet_id).with_for_update())
    w = wr.scalar_one()
    if tx.type.value == "withdrawal":
        amount = Decimal(str(tx.amount))
        if Decimal(str(w.frozen or 0)) < amount or Decimal(str(w.balance)) < amount:
            raise HTTPException(409, "withdrawal funds are not fully reserved")
        w.balance = Decimal(str(w.balance)) - amount
        w.frozen = Decimal(str(w.frozen or 0)) - amount
    elif tx.type.value == "deposit":
        amount = Decimal(str(tx.amount))
        w.balance = Decimal(str(w.balance)) + amount

    if fx_snapshot is not None:
        signed_amount = -amount if tx.type.value == "withdrawal" else amount
        try:
            ledger_entry = await post_usd_ledger_entry(
                s,
                tenant_id=tx.tenant_id,
                user_id=tx.user_id,
                entry_type=f"admin_{tx.type.value}_approval",
                native_amount=signed_amount,
                native_currency=tx.currency,
                fx_snapshot=fx_snapshot,
                idempotency_key=f"admin-approval:{tx.id}",
                transaction_id=tx.id,
                meta={"approved_by": str(user["sub"])},
            )
        except ValueError as exc:
            raise HTTPException(503, "a valid live USD FX quote is required to approve this payment") from exc
        tx.usd_amount = abs(ledger_entry.usd_amount)
        tx.fx_rate_to_usd = ledger_entry.fx_rate_to_usd
        tx.fx_rate_source = ledger_entry.fx_rate_source
        tx.fx_rate_fetched_at = ledger_entry.fx_rate_fetched_at
    tx.status = TxStatus.completed
    tx.completed_at = datetime.utcnow()
    tx.approved_by = user["sub"]
    await s.commit()
    return {"ok": True}


@router.post("/reject/{tx_id}")
async def reject(tx_id: str, user=Depends(require_admin), s: AsyncSession = Depends(db)):
    try:
        transaction_id = uuid.UUID(tx_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise HTTPException(400, "invalid transaction id") from exc

    res = await s.execute(
        select(Transaction).where(Transaction.id == transaction_id).with_for_update()
    )
    tx = res.scalar_one_or_none()
    if not tx:
        raise HTTPException(404, "tx not found")
    if tx.status not in (TxStatus.requires_approval, TxStatus.pending, TxStatus.processing):
        raise HTTPException(400, "tx can no longer be rejected")
    if tx.type.value == "withdrawal":
        wr = await s.execute(select(Wallet).where(Wallet.id == tx.wallet_id).with_for_update())
        w = wr.scalar_one()
        w.frozen = Decimal(str(w.frozen)) - Decimal(str(tx.amount))
    tx.status = TxStatus.cancelled
    tx.completed_at = datetime.utcnow()
    tx.approved_by = user["sub"]
    await s.commit()
    return {"ok": True}
