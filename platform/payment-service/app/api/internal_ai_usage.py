"""Private wallet reservation and settlement API for AI inference metering.

The dedicated secret is separate from all other internal payment bridges.
Every operation locks the wallet and journal row and is idempotent.
"""
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal
from app.core.security import require_ai_usage_key
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet

router = APIRouter(dependencies=[Depends(require_ai_usage_key)])


async def db():
    async with SessionLocal() as session:
        yield session


class ReserveIn(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=8)
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    idempotency_key: str = Field(min_length=8, max_length=128)
    reference: str = Field(min_length=1, max_length=128)
    metadata: dict = Field(default_factory=dict)


class SettleIn(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=8)
    reservation_id: str
    amount: Decimal = Field(ge=0, max_digits=20, decimal_places=8)
    idempotency_key: str = Field(min_length=8, max_length=128)
    reference: str = Field(min_length=1, max_length=128)
    metadata: dict = Field(default_factory=dict)


class ReleaseIn(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=8)
    reservation_id: str
    idempotency_key: str = Field(min_length=8, max_length=128)


@router.post("/reserve")
async def reserve(body: ReserveIn, s=Depends(db)):
    currency = body.currency.upper()
    existing = await s.scalar(select(Transaction).where(
        Transaction.tenant_id == body.tenant_id,
        Transaction.user_id == body.user_id,
        Transaction.type == TxType.withdrawal,
        Transaction.idempotency_key == body.idempotency_key,
    ).with_for_update())
    if existing:
        existing_reserved = Decimal(str((existing.meta or {}).get("reserved_amount", existing.amount)))
        if existing.currency != currency or existing_reserved != body.amount:
            raise HTTPException(409, "AI usage idempotency conflict")
        if existing.status == TxStatus.cancelled:
            raise HTTPException(409, "AI usage reservation was already released")
        return {"reservation_id": str(existing.id), "status": existing.status.value, "reserved_amount": str((existing.meta or {}).get("reserved_amount", existing.amount)), "duplicate": True}

    wallet = await s.scalar(select(Wallet).where(
        Wallet.tenant_id == body.tenant_id, Wallet.user_id == body.user_id, Wallet.currency == currency,
    ).with_for_update())
    if not wallet:
        raise HTTPException(402, f"No {currency} wallet exists; add funds before using this paid model")
    existing = await s.scalar(select(Transaction).where(
        Transaction.tenant_id == body.tenant_id, Transaction.user_id == body.user_id,
        Transaction.type == TxType.withdrawal, Transaction.idempotency_key == body.idempotency_key,
    ).with_for_update())
    if existing:
        await s.rollback()
        if existing.currency != currency or Decimal(str((existing.meta or {}).get("reserved_amount", existing.amount))) != body.amount:
            raise HTTPException(409, "AI usage idempotency conflict")
        return {"reservation_id": str(existing.id), "status": existing.status.value, "reserved_amount": str((existing.meta or {}).get("reserved_amount", existing.amount)), "duplicate": True}

    available = Decimal(str(wallet.balance)) - Decimal(str(wallet.frozen))
    if available < body.amount:
        raise HTTPException(402, {"message": "Insufficient available wallet balance", "required": str(body.amount), "available": str(max(available, Decimal("0"))), "currency": currency})
    wallet.frozen = Decimal(str(wallet.frozen)) + body.amount
    reservation = Transaction(
        tenant_id=body.tenant_id, user_id=body.user_id, wallet_id=wallet.id,
        type=TxType.withdrawal, method=PaymentMethod.manual, status=TxStatus.processing,
        amount=body.amount, fee=Decimal("0"), currency=currency,
        reference=body.reference, idempotency_key=body.idempotency_key,
        meta={"source": "ai-usage-metering", "reserved_amount": str(body.amount), "settled_amount": "0", **body.metadata},
    )
    s.add(reservation)
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        existing = await s.scalar(select(Transaction).where(
            Transaction.tenant_id == body.tenant_id, Transaction.user_id == body.user_id,
            Transaction.type == TxType.withdrawal, Transaction.idempotency_key == body.idempotency_key,
        ))
        if existing and existing.currency == currency and Decimal(str(existing.amount)) == body.amount:
            return {"reservation_id": str(existing.id), "status": existing.status.value, "reserved_amount": str((existing.meta or {}).get("reserved_amount", existing.amount)), "duplicate": True}
        raise HTTPException(409, "AI usage reservation conflict")
    return {"reservation_id": str(reservation.id), "status": "processing", "reserved_amount": str(body.amount), "duplicate": False}


@router.post("/settle")
async def settle(body: SettleIn, s=Depends(db)):
    reservation = await s.scalar(select(Transaction).where(
        Transaction.id == body.reservation_id, Transaction.tenant_id == body.tenant_id,
        Transaction.user_id == body.user_id, Transaction.type == TxType.withdrawal,
        Transaction.idempotency_key == body.idempotency_key,
    ).with_for_update())
    if not reservation:
        raise HTTPException(404, "AI usage reservation not found")
    if reservation.status == TxStatus.completed:
        meta = reservation.meta or {}
        if Decimal(str(meta.get("settled_amount", reservation.amount))) != body.amount:
            raise HTTPException(409, "AI usage settlement idempotency conflict")
        return {"reservation_id": str(reservation.id), "status": "completed", "charged_amount": str(body.amount), "duplicate": True}
    if reservation.status != TxStatus.processing:
        raise HTTPException(409, "AI usage reservation is not active")
    if reservation.currency != body.currency.upper():
        raise HTTPException(409, "AI usage currency mismatch")
    meta = dict(reservation.meta or {})
    reserved = Decimal(str(meta.get("reserved_amount", reservation.amount)))
    if body.amount > reserved:
        raise HTTPException(409, "Actual AI usage exceeded the preauthorized amount; settlement blocked")
    wallet = await s.scalar(select(Wallet).where(
        Wallet.id == reservation.wallet_id, Wallet.tenant_id == body.tenant_id,
        Wallet.user_id == body.user_id, Wallet.currency == body.currency.upper(),
    ).with_for_update())
    if not wallet or Decimal(str(wallet.frozen)) < reserved or Decimal(str(wallet.balance)) < body.amount:
        raise HTTPException(409, "Wallet reservation is inconsistent; settlement blocked")
    wallet.frozen = Decimal(str(wallet.frozen)) - reserved
    wallet.balance = Decimal(str(wallet.balance)) - body.amount
    reservation.amount = body.amount
    reservation.status = TxStatus.completed
    reservation.completed_at = datetime.utcnow()
    meta.update(body.metadata)
    meta["reserved_amount"] = str(reserved)
    meta["settled_amount"] = str(body.amount)
    reservation.meta = meta
    await s.commit()
    return {"reservation_id": str(reservation.id), "status": "completed", "charged_amount": str(body.amount), "duplicate": False}


@router.post("/release")
async def release(body: ReleaseIn, s=Depends(db)):
    reservation = await s.scalar(select(Transaction).where(
        Transaction.id == body.reservation_id, Transaction.tenant_id == body.tenant_id,
        Transaction.user_id == body.user_id, Transaction.type == TxType.withdrawal,
        Transaction.idempotency_key == body.idempotency_key,
    ).with_for_update())
    if not reservation:
        return {"reservation_id": body.reservation_id, "status": "not_found"}
    if reservation.status == TxStatus.cancelled:
        return {"reservation_id": str(reservation.id), "status": "released", "duplicate": True}
    if reservation.status != TxStatus.processing:
        raise HTTPException(409, "Only an active AI usage reservation can be released")
    meta = dict(reservation.meta or {})
    reserved = Decimal(str(meta.get("reserved_amount", reservation.amount)))
    wallet = await s.scalar(select(Wallet).where(
        Wallet.id == reservation.wallet_id, Wallet.tenant_id == body.tenant_id,
        Wallet.user_id == body.user_id, Wallet.currency == body.currency.upper(),
    ).with_for_update())
    if not wallet or Decimal(str(wallet.frozen)) < reserved:
        raise HTTPException(409, "Wallet reservation is inconsistent; release blocked")
    wallet.frozen = Decimal(str(wallet.frozen)) - reserved
    reservation.status = TxStatus.cancelled
    reservation.meta = {**meta, "released_at": datetime.utcnow().isoformat()}
    await s.commit()
    return {"reservation_id": str(reservation.id), "status": "released", "duplicate": False}
