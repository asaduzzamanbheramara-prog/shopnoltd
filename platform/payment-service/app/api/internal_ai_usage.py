"""Internal AI usage metering against the canonical user wallet.

Lifecycle: reserve (before the provider call) -> settle (actual usage) or release.
A reservation is a ``processing`` withdrawal whose amount is held in
``wallet.frozen``. ``processing`` keeps it out of the manual approval queue.
The wallet row is always locked first, which serialises every state change.
The caller supplies the verified Keycloak subject, never an email address.
"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.core.db import SessionLocal
from app.core.security import require_ai_usage_key
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

router = APIRouter(dependencies=[Depends(require_ai_usage_key)])

# Far longer than the inference timeout: only abandoned requests get this old.
RESERVATION_TTL = timedelta(minutes=30)
ZERO = Decimal("0")
# A hold whose provider call started is never expired automatically.
NOT_STARTED = Transaction.meta["provider_started"].astext.is_distinct_from("true")


async def db():
    async with SessionLocal() as session:
        yield session


class AIUsageKey(BaseModel):
    tenant_id: str = Field(default="default", min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    currency: str = Field(default="BDT", pattern="^BDT$")
    idempotency_key: str = Field(min_length=8, max_length=128)


class AIUsageRelease(AIUsageKey):
    provider_not_billed: bool = False


class AIUsageReserve(AIUsageKey):
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    reference: str = Field(min_length=1, max_length=128)
    model: str = Field(min_length=1, max_length=128)


class AIUsageSettle(AIUsageKey):
    amount: Decimal = Field(ge=0, max_digits=20, decimal_places=8)
    total_tokens: int = Field(ge=1, le=100_000_000)
    prompt_tokens: int | None = Field(default=None, ge=0, le=100_000_000)
    completion_tokens: int | None = Field(default=None, ge=0, le=100_000_000)

    @model_validator(mode="after")
    def validate_token_sum(self):
        if (self.prompt_tokens is None) != (self.completion_tokens is None):
            raise ValueError("prompt_tokens and completion_tokens must be supplied together")
        if self.prompt_tokens is not None:
            if self.prompt_tokens + self.completion_tokens != self.total_tokens:
                raise ValueError("split token counts must equal total_tokens")
        return self


async def _lock_wallet(s, body: AIUsageKey) -> Wallet:
    # Create-if-missing without rollback, then lock.
    await s.execute(
        insert(Wallet)
        .values(tenant_id=body.tenant_id, user_id=body.user_id, currency=body.currency,
                balance=ZERO, frozen=ZERO)
        .on_conflict_do_nothing(index_elements=["tenant_id", "user_id", "currency"])
    )
    return await s.scalar(
        select(Wallet).where(
            Wallet.tenant_id == body.tenant_id,
            Wallet.user_id == body.user_id,
            Wallet.currency == body.currency,
        ).with_for_update()
    )


async def _find(s, body: AIUsageKey) -> Transaction | None:
    tx = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == body.tenant_id,
            Transaction.user_id == body.user_id,
            Transaction.type == TxType.withdrawal,
            Transaction.idempotency_key == body.idempotency_key,
        )
    )
    if tx is not None and (tx.meta or {}).get("source") != "ai-usage":
        raise HTTPException(409, "Idempotency key belongs to another transaction")
    return tx


def _close(wallet: Wallet, tx: Transaction, status: TxStatus) -> None:
    wallet.frozen = Decimal(wallet.frozen) - Decimal(tx.amount)
    tx.status = status
    tx.completed_at = datetime.utcnow()


async def _expire_stale(s, wallet: Wallet) -> None:
    stale = await s.scalars(
        select(Transaction).where(
            Transaction.wallet_id == wallet.id,
            Transaction.type == TxType.withdrawal,
            Transaction.status == TxStatus.processing,
            Transaction.meta["source"].astext == "ai-usage",
            Transaction.created_at < datetime.utcnow() - RESERVATION_TTL,
            NOT_STARTED,
        )
    )
    for tx in stale.all():
        _close(wallet, tx, TxStatus.cancelled)



async def expire_stale_ai_usage_reservations(s, batch_size: int = 100) -> int:
    """Release abandoned AI holds in bounded batches.

    Wallet rows are locked with SKIP LOCKED, so multiple Payment Service
    replicas can run this lightweight sweeper without double-releasing holds.
    """
    stale_wallet_ids = (
        select(Transaction.wallet_id)
        .where(
            Transaction.type == TxType.withdrawal,
            Transaction.status == TxStatus.processing,
            Transaction.meta["source"].astext == "ai-usage",
            Transaction.created_at < datetime.utcnow() - RESERVATION_TTL,
            NOT_STARTED,
        )
        .distinct()
    )
    wallets = await s.scalars(
        select(Wallet)
        .where(Wallet.id.in_(stale_wallet_ids))
        .order_by(Wallet.id)
        .limit(max(1, min(batch_size, 500)))
        .with_for_update(skip_locked=True)
    )
    count = 0
    for wallet in wallets.all():
        before = Decimal(wallet.frozen or ZERO)
        await _expire_stale(s, wallet)
        after = Decimal(wallet.frozen or ZERO)
        count += int(before != after)
    if count:
        await s.commit()
    else:
        await s.rollback()
    return count


def _result(tx: Transaction, wallet: Wallet, duplicate: bool) -> dict:
    return {
        "transaction_id": str(tx.id),
        "status": tx.status.value,
        "amount": str(tx.amount),
        "currency": tx.currency,
        "balance": str(wallet.balance),
        "shortfall": str((tx.meta or {}).get("shortfall", "0")),
        "duplicate": duplicate,
    }


@router.post("/reserve")
async def reserve_ai_usage(body: AIUsageReserve, s=Depends(db)):
    wallet = await _lock_wallet(s, body)
    await _expire_stale(s, wallet)
    tx = await _find(s, body)
    # A cancelled reservation (provider failure) may be retried; anything else may not.
    if tx is not None and tx.status != TxStatus.cancelled:
        raise HTTPException(409, "This AI request was already started or charged")
    if Decimal(wallet.balance) - Decimal(wallet.frozen) < body.amount:
        await s.commit()  # keep any expired holds released
        raise HTTPException(402, "Insufficient available wallet balance")
    if tx is None:
        tx = Transaction(
            tenant_id=body.tenant_id, user_id=body.user_id, wallet_id=wallet.id,
            type=TxType.withdrawal, method=PaymentMethod.transfer, fee=ZERO,
            currency=body.currency, idempotency_key=body.idempotency_key,
        )
        s.add(tx)
    tx.status = TxStatus.processing
    tx.amount = body.amount
    tx.reference = tx.external_id = body.reference
    tx.created_at = datetime.utcnow()
    tx.completed_at = None
    tx.meta = {"source": "ai-usage", "model": body.model, "reserved": str(body.amount)}
    wallet.frozen = Decimal(wallet.frozen) + body.amount
    await s.commit()
    return _result(tx, wallet, False)


@router.post("/start")
async def start_ai_usage(body: AIUsageKey, s=Depends(db)):
    wallet = await _lock_wallet(s, body)
    tx = await _find(s, body)
    if tx is None:
        raise HTTPException(404, "AI usage reservation not found")
    if tx.status != TxStatus.processing:
        raise HTTPException(409, "AI usage reservation is no longer active")
    tx.meta = {**(tx.meta or {}), "provider_started": True}
    await s.commit()
    return _result(tx, wallet, False)


@router.post("/settle")
async def settle_ai_usage(body: AIUsageSettle, s=Depends(db)):
    wallet = await _lock_wallet(s, body)
    tx = await _find(s, body)
    if tx is None:
        raise HTTPException(404, "AI usage reservation not found")
    meta = dict(tx.meta or {})
    if tx.status == TxStatus.completed:
        if (
            meta.get("requested") != str(body.amount.normalize())
            or meta.get("total_tokens") != body.total_tokens
            or meta.get("prompt_tokens") != body.prompt_tokens
            or meta.get("completion_tokens") != body.completion_tokens
        ):
            raise HTTPException(409, "AI usage was already settled with different usage or charge")
        return _result(tx, wallet, True)
    if tx.status != TxStatus.processing:
        raise HTTPException(409, "AI usage reservation is no longer active")
    if not meta.get("provider_started"):
        raise HTTPException(409, "Provider call has not been marked as started")

    _close(wallet, tx, TxStatus.completed)
    # Actual usage can exceed the estimate; never take funds held for something else.
    available = max(Decimal(wallet.balance) - Decimal(wallet.frozen), ZERO)
    charged = min(body.amount, available)
    wallet.balance = Decimal(wallet.balance) - charged
    tx.amount = charged
    tx.meta = {
        **meta,
        "requested": str(body.amount.normalize()),
        "shortfall": str(body.amount - charged),
        "total_tokens": body.total_tokens,
        "prompt_tokens": body.prompt_tokens,
        "completion_tokens": body.completion_tokens,
    }
    await s.commit()
    return _result(tx, wallet, False)


@router.post("/release")
async def release_ai_usage(body: AIUsageRelease, s=Depends(db)):
    wallet = await _lock_wallet(s, body)
    tx = await _find(s, body)
    if tx is None:
        raise HTTPException(404, "AI usage reservation not found")
    if tx.status == TxStatus.processing:
        if (tx.meta or {}).get("provider_started") and not getattr(body, "provider_not_billed", False):
            raise HTTPException(409, "Provider call started; this hold needs review")
        _close(wallet, tx, TxStatus.cancelled)
        await s.commit()
        return _result(tx, wallet, False)
    if tx.status == TxStatus.cancelled:
        return _result(tx, wallet, True)
    raise HTTPException(409, "A settled AI charge cannot be released")
