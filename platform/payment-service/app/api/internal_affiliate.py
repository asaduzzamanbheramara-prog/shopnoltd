"""Dedicated idempotent wallet credits for verified affiliate settlements.

Every newly applied credit receives a USD accounting snapshot in the same
PostgreSQL transaction as its wallet and transaction mutations.
"""
from decimal import Decimal
from hashlib import sha256

from app.core.db import SessionLocal
from app.core.security import require_affiliate_payment_key
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet
from app.services.accounting_ledger import post_usd_ledger_entry
from app.services.fx_provider import FxProviderUnavailableError, fetch_fx_snapshot
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(dependencies=[Depends(require_affiliate_payment_key)])


async def db():
    async with SessionLocal() as session:
        yield session


class AffiliateWalletCredit(BaseModel):
    tenant_id: str = Field(default="default", min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=8)
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    idempotency_key: str = Field(min_length=8, max_length=128)
    reference: str = Field(min_length=1, max_length=128)


@router.post("/wallet-credit")
async def affiliate_wallet_credit(body: AffiliateWalletCredit, s: AsyncSession = Depends(db)):
    currency = body.currency.upper()
    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == body.tenant_id,
            Transaction.user_id == body.user_id,
            Transaction.type == TxType.deposit,
            Transaction.idempotency_key == body.idempotency_key,
        )
    )
    if existing:
        if (
            existing.currency != currency
            or Decimal(existing.amount) != body.amount
            or existing.reference != body.reference
        ):
            raise HTTPException(409, "idempotency key already belongs to a different credit")
        # Do not retroactively value a pre-ledger transaction using today's FX.
        return {
            "transaction_id": str(existing.id),
            "status": existing.status.value,
            "amount": str(existing.amount),
            "currency": existing.currency,
            "duplicate": True,
            "accounting_recorded": existing.usd_amount is not None,
        }

    # Resolve FX before taking a wallet lock. A missing/stale quote fails closed
    # without changing wallet balance or creating a transaction.
    try:
        fx_snapshot = await fetch_fx_snapshot(currency)
    except (FxProviderUnavailableError, ValueError) as exc:
        raise HTTPException(503, "a fresh live USD FX quote is required for this credit") from exc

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
                raise HTTPException(409, "wallet creation conflict")

    wallet.balance = Decimal(wallet.balance) + body.amount
    tx = Transaction(
        tenant_id=body.tenant_id,
        user_id=body.user_id,
        wallet_id=wallet.id,
        type=TxType.deposit,
        method=PaymentMethod.transfer,
        status=TxStatus.completed,
        amount=body.amount,
        fee=Decimal("0"),
        currency=currency,
        reference=body.reference,
        idempotency_key=body.idempotency_key,
        meta={"source": "affiliate-settlement", "reference": body.reference},
    )
    s.add(tx)

    try:
        # Obtain the transaction UUID before linking the ledger row. Both rows
        # and the wallet mutation remain in this same uncommitted DB transaction.
        await s.flush()
        ledger_entry = await post_usd_ledger_entry(
            s,
            tenant_id=body.tenant_id,
            user_id=body.user_id,
            transaction_id=tx.id,
            entry_type="affiliate_wallet_credit",
            native_amount=body.amount,
            native_currency=currency,
            fx_snapshot=fx_snapshot,
            idempotency_key="affiliate-wallet-credit:" + sha256(body.idempotency_key.encode("utf-8")).hexdigest(),
            meta={"reference": body.reference, "source": "affiliate-settlement"},
        )
        tx.usd_amount = ledger_entry.usd_amount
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
                Transaction.type == TxType.deposit,
                Transaction.idempotency_key == body.idempotency_key,
            )
        )
        if (
            existing
            and existing.currency == currency
            and Decimal(existing.amount) == body.amount
            and existing.reference == body.reference
        ):
            return {
                "transaction_id": str(existing.id),
                "status": existing.status.value,
                "amount": str(existing.amount),
                "currency": existing.currency,
                "duplicate": True,
                "accounting_recorded": existing.usd_amount is not None,
            }
        raise HTTPException(409, "affiliate wallet credit idempotency conflict")
    except ValueError as exc:
        await s.rollback()
        raise HTTPException(503, "a valid live USD FX quote is required for this credit") from exc

    return {
        "transaction_id": str(tx.id),
        "status": tx.status.value,
        "amount": str(tx.amount),
        "currency": currency,
        "duplicate": False,
        "accounting_recorded": True,
        "usd_amount": str(tx.usd_amount),
        "fx_rate_to_usd": str(tx.fx_rate_to_usd),
        "fx_rate_source": tx.fx_rate_source,
        "fx_rate_fetched_at": tx.fx_rate_fetched_at.isoformat(),
    }
