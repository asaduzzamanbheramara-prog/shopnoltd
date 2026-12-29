"""Internal, debit-only AI usage metering against the canonical user wallet.

A dedicated service credential is required. The caller supplies the verified
Keycloak subject, never an email address. All debits become normal payment
transactions and are visible in the user's wallet history.
"""
from datetime import datetime
from decimal import Decimal

from app.core.db import SessionLocal
from app.core.security import require_ai_usage_key
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

router = APIRouter(dependencies=[Depends(require_ai_usage_key)])


async def db():
    async with SessionLocal() as session:
        yield session


class AIUsageDebit(BaseModel):
    tenant_id: str = Field(default="default", min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    currency: str = Field(default="BDT", pattern="^BDT$")
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    idempotency_key: str = Field(min_length=8, max_length=128)
    reference: str = Field(min_length=1, max_length=128)
    model: str = Field(min_length=1, max_length=128)
    total_tokens: int = Field(ge=1, le=100_000_000)
    prompt_tokens: int | None = Field(default=None, ge=0, le=100_000_000)
    completion_tokens: int | None = Field(default=None, ge=0, le=100_000_000)

    @model_validator(mode="after")
    def validate_token_sum(self):
        if (self.prompt_tokens is None) != (self.completion_tokens is None):
            raise ValueError("prompt_tokens and completion_tokens must be supplied together")
        if self.prompt_tokens is not None and self.completion_tokens is not None:
            if self.prompt_tokens + self.completion_tokens != self.total_tokens:
                raise ValueError("split token counts must equal total_tokens")
        return self


@router.post("/debit")
async def debit_ai_usage(body: AIUsageDebit, s=Depends(db)):
    currency = body.currency.upper()
    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == body.tenant_id,
            Transaction.user_id == body.user_id,
            Transaction.type == TxType.withdrawal,
            Transaction.idempotency_key == body.idempotency_key,
        )
    )
    if existing:
        meta = existing.meta or {}
        if (
            (existing.meta or {}).get("source") != "ai-usage"
            or existing.status != TxStatus.completed
            or existing.currency != currency
            or Decimal(existing.amount) != body.amount
            or existing.reference != body.reference
            or meta.get("model") != body.model
            or int(meta.get("total_tokens", -1)) != body.total_tokens
            or meta.get("prompt_tokens") != body.prompt_tokens
            or meta.get("completion_tokens") != body.completion_tokens
        ):
            raise HTTPException(409, "AI usage idempotency key conflicts with a different charge")
        wallet = await s.scalar(select(Wallet).where(Wallet.id == existing.wallet_id))
        return {
            "transaction_id": str(existing.id),
            "status": existing.status.value,
            "amount": str(existing.amount),
            "currency": existing.currency,
            "balance": str(wallet.balance) if wallet else None,
            "duplicate": True,
        }

    wallet = await s.scalar(
        select(Wallet).where(
            Wallet.tenant_id == body.tenant_id,
            Wallet.user_id == body.user_id,
            Wallet.currency == currency,
        ).with_for_update()
    )
    if wallet is None:
        wallet = Wallet(
            tenant_id=body.tenant_id,
            user_id=body.user_id,
            currency=currency,
            balance=Decimal("0"),
            frozen=Decimal("0"),
        )
        s.add(wallet)
        try:
            await s.flush()
        except IntegrityError:
            await s.rollback()
            wallet = await s.scalar(
                select(Wallet).where(
                    Wallet.tenant_id == body.tenant_id,
                    Wallet.user_id == body.user_id,
                    Wallet.currency == currency,
                ).with_for_update()
            )
            if wallet is None:
                raise HTTPException(409, "Wallet creation conflict")

    available = Decimal(wallet.balance) - Decimal(wallet.frozen or 0)
    if available < body.amount:
        raise HTTPException(402, "Insufficient available wallet balance")

    wallet.balance = Decimal(wallet.balance) - body.amount
    tx = Transaction(
        tenant_id=body.tenant_id,
        user_id=body.user_id,
        wallet_id=wallet.id,
        type=TxType.withdrawal,
        method=PaymentMethod.transfer,
        status=TxStatus.completed,
        amount=body.amount,
        fee=Decimal("0"),
        currency=currency,
        external_id=body.reference,
        reference=body.reference,
        idempotency_key=body.idempotency_key,
        completed_at=datetime.utcnow(),
        meta={
            "source": "ai-usage",
            "model": body.model,
            "total_tokens": body.total_tokens,
            "prompt_tokens": body.prompt_tokens,
            "completion_tokens": body.completion_tokens,
            "reference": body.reference,
        },
    )
    s.add(tx)
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        existing = await s.scalar(
            select(Transaction).where(
                Transaction.tenant_id == body.tenant_id,
                Transaction.user_id == body.user_id,
                Transaction.type == TxType.withdrawal,
                Transaction.idempotency_key == body.idempotency_key,
            )
        )
        if existing:
            meta = existing.meta or {}
            if (
                (existing.meta or {}).get("source") == "ai-usage"
                and existing.status == TxStatus.completed
                and existing.currency == currency
                and Decimal(existing.amount) == body.amount
                and existing.reference == body.reference
                and meta.get("model") == body.model
                and int(meta.get("total_tokens", -1)) == body.total_tokens
                and meta.get("prompt_tokens") == body.prompt_tokens
                and meta.get("completion_tokens") == body.completion_tokens
            ):
                wallet = await s.scalar(select(Wallet).where(Wallet.id == existing.wallet_id))
                return {
                    "transaction_id": str(existing.id),
                    "status": existing.status.value,
                    "amount": str(existing.amount),
                    "currency": existing.currency,
                    "balance": str(wallet.balance) if wallet else None,
                    "duplicate": True,
                }
        raise HTTPException(409, "AI usage idempotency conflict")
    return {
        "transaction_id": str(tx.id),
        "status": tx.status.value,
        "amount": str(tx.amount),
        "currency": currency,
        "balance": str(wallet.balance),
        "duplicate": False,
    }
