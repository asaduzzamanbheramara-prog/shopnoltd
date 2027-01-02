"""Privileged, idempotent ad-network wallet operations.

New credits and debits are recorded in the canonical USD ledger atomically
with their native-currency wallet and transaction mutations.
"""
from decimal import Decimal
from hashlib import sha256

from app.core.db import SessionLocal
from app.core.security import require_internal_key
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet
from app.services.accounting_ledger import post_usd_ledger_entry
from app.services.fx_provider import FxProviderUnavailableError, fetch_fx_snapshot
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(dependencies=[Depends(require_internal_key)])


async def db():
    async with SessionLocal() as s:
        yield s


class AdWalletOperation(BaseModel):
    tenant_id: str = Field(default="default", min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=8)
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    operation: str = Field(pattern="^(debit|credit)$")
    idempotency_key: str = Field(min_length=8, max_length=128)
    reference: str = Field(min_length=1, max_length=128)


def _duplicate_response(existing: Transaction, operation: str) -> dict:
    return {
        "transaction_id": str(existing.id),
        "status": existing.status.value,
        "amount": str(existing.amount),
        "currency": existing.currency,
        "operation": operation,
        "reference": existing.reference,
        "duplicate": True,
        "accounting_recorded": existing.usd_amount is not None,
    }


@router.post("/wallet-operation")
async def ad_wallet_operation(body: AdWalletOperation, s: AsyncSession = Depends(db)):
    currency = body.currency.upper()
    expected_type = TxType.withdrawal if body.operation == "debit" else TxType.deposit

    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == body.tenant_id,
            Transaction.user_id == body.user_id,
            Transaction.idempotency_key == body.idempotency_key,
        )
    )
    if existing:
        if (
            existing.type != expected_type
            or existing.currency != currency
            or Decimal(existing.amount) != body.amount
            or existing.reference != body.reference
        ):
            raise HTTPException(409, "idempotency key already belongs to a different operation or amount")
        return _duplicate_response(existing, body.operation)

    try:
        fx_snapshot = await fetch_fx_snapshot(currency)
    except (FxProviderUnavailableError, ValueError) as exc:
        raise HTTPException(503, "a fresh live USD FX quote is required for this operation") from exc

    wallet = await s.scalar(
        select(Wallet)
        .where(
            Wallet.tenant_id == body.tenant_id,
            Wallet.user_id == body.user_id,
            Wallet.currency == currency,
        )
        .with_for_update()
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
                select(Wallet)
                .where(
                    Wallet.tenant_id == body.tenant_id,
                    Wallet.user_id == body.user_id,
                    Wallet.currency == currency,
                )
                .with_for_update()
            )
            if wallet is None:
                raise HTTPException(409, "wallet creation conflict")

    if body.operation == "debit":
        available = Decimal(wallet.balance) - Decimal(wallet.frozen or 0)
        if available < body.amount:
            raise HTTPException(409, "insufficient available wallet balance")
        wallet.balance = Decimal(wallet.balance) - body.amount
        signed_amount = -body.amount
        entry_type = "ad_network_debit"
        tx_type = TxType.withdrawal
    else:
        wallet.balance = Decimal(wallet.balance) + body.amount
        signed_amount = body.amount
        entry_type = "ad_network_credit"
        tx_type = TxType.deposit

    tx = Transaction(
        tenant_id=body.tenant_id,
        user_id=body.user_id,
        wallet_id=wallet.id,
        type=tx_type,
        method=PaymentMethod.transfer,
        status=TxStatus.completed,
        amount=body.amount,
        fee=Decimal("0"),
        currency=currency,
        reference=body.reference,
        idempotency_key=body.idempotency_key,
        meta={"source": "ad-network", "reference": body.reference, "operation": body.operation},
    )
    s.add(tx)

    try:
        await s.flush()
        ledger_entry = await post_usd_ledger_entry(
            s,
            tenant_id=body.tenant_id,
            user_id=body.user_id,
            transaction_id=tx.id,
            entry_type=entry_type,
            native_amount=signed_amount,
            native_currency=currency,
            fx_snapshot=fx_snapshot,
            idempotency_key="ad-network-wallet:" + sha256(body.idempotency_key.encode("utf-8")).hexdigest(),
            meta={"reference": body.reference, "operation": body.operation, "source": "ad-network"},
        )
        # Transaction stores the positive magnitude; the append-only ledger
        # carries the signed debit/credit direction.
        tx.usd_amount = abs(ledger_entry.usd_amount)
        tx.fx_rate_to_usd = ledger_entry.fx_rate_to_usd
        tx.fx_rate_source = ledger_entry.fx_rate_source
        tx.fx_rate_fetched_at = ledger_entry.fx_rate_fetched_at
        await s.commit()
    except IntegrityError:
        await s.rollback()
        existing = await s.scalar(
            select(Transaction).where(
                Transaction.tenant_id == body.tenant_id,
                Transaction.user_id == body.user_id,
                Transaction.idempotency_key == body.idempotency_key,
            )
        )
        if (
            existing
            and existing.type == expected_type
            and existing.currency == currency
            and Decimal(existing.amount) == body.amount
            and existing.reference == body.reference
        ):
            return _duplicate_response(existing, body.operation)
        raise HTTPException(409, "ad-network wallet operation idempotency conflict")
    except ValueError as exc:
        await s.rollback()
        raise HTTPException(503, "a valid live USD FX quote is required for this operation") from exc

    return {
        "transaction_id": str(tx.id),
        "status": tx.status.value,
        "amount": str(tx.amount),
        "currency": currency,
        "operation": body.operation,
        "reference": body.reference,
        "duplicate": False,
        "accounting_recorded": True,
        "usd_amount": str(tx.usd_amount),
        "fx_rate_to_usd": str(tx.fx_rate_to_usd),
        "fx_rate_source": tx.fx_rate_source,
        "fx_rate_fetched_at": tx.fx_rate_fetched_at.isoformat(),
    }

ai_router = APIRouter(dependencies=[Depends(require_ai_billing_key)])


@ai_router.post("/wallet-operation")
async def ai_wallet_operation(body: AdWalletOperation, s: AsyncSession = Depends(db)):
    parts = body.idempotency_key.split(":")
    step = "hold" if body.operation == "debit" else "refund"
    if len(parts) != 3 or parts[0] != "ai" or parts[2] != step or not body.reference.startswith("ai:"):
        raise HTTPException(403, "not an AI billing operation")
    if body.operation == "credit":
        hold = await s.scalar(
            select(Transaction).where(
                Transaction.tenant_id == body.tenant_id,
                Transaction.user_id == body.user_id,
                Transaction.idempotency_key == f"ai:{parts[1]}:hold",
            )
        )
        if (
            hold is None
            or hold.type != TxType.withdrawal
            or hold.currency != body.currency.upper()
            or hold.reference != body.reference
            or body.amount > Decimal(hold.amount)
        ):
            raise HTTPException(403, "refund does not match an AI hold")
    return await ad_wallet_operation(body, s)
