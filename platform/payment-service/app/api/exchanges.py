"""Currency exchange with transaction-time USD accounting snapshots."""

import hashlib
from decimal import Decimal

from app.core.db import SessionLocal
from app.core.security import verify_token
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet
from app.providers.exchange_client import convert
from app.services.accounting_ledger import post_usd_ledger_entry
from app.services.fx_provider import FxProviderUnavailableError, fetch_fx_snapshots
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token(creds.credentials)


class RateOut(BaseModel):
    from_currency: str
    to_currency: str
    rate: float
    timestamp: str


@router.get("/rate", response_model=RateOut)
async def rate(from_currency: str, to_currency: str, user=Depends(current_user)):
    frm = from_currency.upper().strip()
    to = to_currency.upper().strip()
    if not 3 <= len(frm) <= 8 or not 3 <= len(to) <= 8:
        raise HTTPException(400, "invalid currency code")
    try:
        snapshots = await fetch_fx_snapshots([frm, to])
        rate_value = _cross_rate_to_destination(
            Decimal(str(snapshots[frm].rate_to_usd)),
            Decimal(str(snapshots[to].rate_to_usd)),
        )
    except (FxProviderUnavailableError, ValueError) as exc:
        raise HTTPException(503, "fresh live FX snapshot is unavailable") from exc
    return RateOut(
        from_currency=frm,
        to_currency=to,
        rate=float(rate_value),
        timestamp=snapshots[frm].fetched_at.isoformat(),
    )


class ConvertIn(BaseModel):
    from_currency: str
    to_currency: str
    amount: Decimal = Field(gt=0)
    idempotency_key: str = Field(min_length=8, max_length=128)


class ConvertOut(BaseModel):
    from_amount: float
    to_amount: float
    rate: float
    fee: float
    from_currency: str
    to_currency: str
    reference: str
    transaction_id: str


def _existing_result(
    existing: Transaction,
    frm: str,
    to: str,
    reference: str,
    requested_amount: Decimal,
) -> ConvertOut:
    meta = existing.meta or {}
    # A replay is valid only for the exact original exchange payload. Reusing
    # an idempotency key with a different amount or destination must fail closed.
    try:
        original_amount = Decimal(str(meta["from_amount"]))
        original_from = str(meta["from_currency"]).upper()
        original_to = str(meta["to_currency"]).upper()
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        raise HTTPException(409, "exchange idempotency record is incomplete") from exc
    if (
        original_amount != requested_amount
        or original_from != frm
        or original_to != to
        or abs(Decimal(str(existing.amount))) != requested_amount
    ):
        raise HTTPException(409, "idempotency key was already used for a different exchange request")
    return ConvertOut(
        from_amount=float(meta["from_amount"]),
        to_amount=float(meta["to_amount"]),
        rate=float(meta["rate"]),
        fee=float(existing.fee),
        from_currency=frm,
        to_currency=to,
        reference=reference,
        transaction_id=str(existing.id),
    )


def _cross_rate_to_destination(source_rate_to_usd: Decimal, destination_rate_to_usd: Decimal) -> Decimal:
    """Destination native units received for one source native unit."""
    if source_rate_to_usd <= 0 or destination_rate_to_usd <= 0:
        raise ValueError("FX snapshots must contain positive rates")
    return source_rate_to_usd / destination_rate_to_usd


def _validate_exchange_provider_rate(provider_rate: Decimal, snapshot_rate: Decimal) -> None:
    """Reject a provider quote that materially disagrees with the accounting FX snapshot."""
    if not provider_rate.is_finite() or provider_rate <= 0:
        raise ValueError("exchange provider returned an invalid rate")
    relative_difference = abs(provider_rate - snapshot_rate) / snapshot_rate
    # One basis point tolerance permits harmless decimal rounding only.
    if relative_difference > Decimal("0.0001"):
        raise ValueError("exchange provider quote does not match the trusted USD FX snapshot")


@router.post("/convert", response_model=ConvertOut)
async def do_convert(body: ConvertIn, user=Depends(current_user), s: AsyncSession = Depends(db)):
    frm = body.from_currency.upper().strip()
    to = body.to_currency.upper().strip()
    if not 3 <= len(frm) <= 8 or not 3 <= len(to) <= 8:
        raise HTTPException(400, "invalid currency code")
    if frm == to:
        raise HTTPException(400, "source and destination currencies must differ")

    tenant_id = str(user.get("tenant_id", "default"))
    user_id = str(user["sub"])
    requested_amount = Decimal(str(body.amount)).quantize(Decimal("0.00000001"))
    digest = hashlib.sha256(body.idempotency_key.encode("utf-8")).hexdigest()
    reference = f"exchange:{digest}"
    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == tenant_id,
            Transaction.user_id == user_id,
            Transaction.type == TxType.exchange,
            Transaction.reference == reference,
            Transaction.status == TxStatus.completed,
            Transaction.currency == frm,
            Transaction.amount < 0,
        )
    )
    if existing:
        return _existing_result(existing, frm, to, reference, requested_amount)

    # Capture both currencies from the same trusted billing-engine snapshot
    # source before any wallet lock or balance mutation.
    try:
        fx_snapshots = await fetch_fx_snapshots([frm, to])
        source_fx, destination_fx = fx_snapshots[frm], fx_snapshots[to]
    except (FxProviderUnavailableError, ValueError):
        raise HTTPException(503, "fresh live FX snapshots are unavailable; exchange was not applied")

    try:
        snapshot_rate = _cross_rate_to_destination(
            Decimal(str(source_fx.rate_to_usd)),
            Decimal(str(destination_fx.rate_to_usd)),
        )
        from_amount = requested_amount
        converted = await convert(frm, to, float(from_amount))
        provider_rate = Decimal(str(converted["rate"]))
        _validate_exchange_provider_rate(provider_rate, snapshot_rate)
        to_amount = (from_amount * snapshot_rate).quantize(Decimal("0.00000001"))
        fee = Decimal(str(converted.get("fee", 0))).quantize(Decimal("0.00000001"))
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(503, "exchange quote is unavailable or inconsistent with the trusted USD FX snapshot") from exc

    if not from_amount.is_finite() or not to_amount.is_finite() or not fee.is_finite():
        raise HTTPException(502, "Exchange provider returned invalid conversion values")
    if from_amount <= 0 or to_amount <= 0 or fee < 0:
        raise HTTPException(502, "Exchange provider returned an invalid conversion")

    # Lock both tenant-owned wallets in deterministic order.
    wallets = {}
    for currency in sorted([frm, to]):
        wallet = await s.scalar(
            select(Wallet)
            .where(
                Wallet.tenant_id == tenant_id,
                Wallet.user_id == user_id,
                Wallet.currency == currency,
            )
            .with_for_update()
        )
        if not wallet:
            if currency == to:
                wallet = Wallet(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    currency=currency,
                    balance=0,
                )
                s.add(wallet)
                await s.flush()
            else:
                raise HTTPException(404, f"{frm} wallet not found")
        wallets[currency] = wallet

    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == tenant_id,
            Transaction.user_id == user_id,
            Transaction.type == TxType.exchange,
            Transaction.reference == reference,
            Transaction.status == TxStatus.completed,
            Transaction.currency == frm,
            Transaction.amount < 0,
        )
    )
    if existing:
        return _existing_result(existing, frm, to, reference, requested_amount)

    source = wallets[frm]
    destination = wallets[to]
    available = Decimal(str(source.balance)) - Decimal(str(source.frozen or 0))
    total_debit = from_amount + fee
    if available < total_debit:
        raise HTTPException(400, f"insufficient available {frm} funds")

    source.balance = Decimal(str(source.balance)) - total_debit
    destination.balance = Decimal(str(destination.balance)) + to_amount

    meta = {
        "from_amount": str(from_amount),
        "to_amount": str(to_amount),
        "rate": str(snapshot_rate),
        "from_currency": frm,
        "to_currency": to,
        "fx_source": "shopnoltd-billing-engine",
        "fee_currency": frm,
    }
    source_tx = Transaction(
        tenant_id=tenant_id,
        user_id=user_id,
        wallet_id=source.id,
        type=TxType.exchange,
        method=PaymentMethod.manual,
        status=TxStatus.completed,
        amount=-from_amount,
        currency=frm,
        fee=fee,
        reference=reference,
        meta=meta,
    )
    destination_tx = Transaction(
        tenant_id=tenant_id,
        user_id=user_id,
        wallet_id=destination.id,
        type=TxType.exchange,
        method=PaymentMethod.manual,
        status=TxStatus.completed,
        amount=to_amount,
        currency=to,
        fee=0,
        reference=reference,
        meta=meta,
    )
    s.add_all([source_tx, destination_tx])

    try:
        await s.flush()
        source_entry = await post_usd_ledger_entry(
            s,
            tenant_id=tenant_id,
            user_id=user_id,
            entry_type="exchange_source_debit",
            native_amount=-from_amount,
            native_currency=frm,
            fx_snapshot=source_fx,
            idempotency_key=f"exchange:{digest}:source",
            transaction_id=source_tx.id,
            meta={"reference": reference, "counter_currency": to},
        )
        destination_entry = await post_usd_ledger_entry(
            s,
            tenant_id=tenant_id,
            user_id=user_id,
            entry_type="exchange_destination_credit",
            native_amount=to_amount,
            native_currency=to,
            fx_snapshot=destination_fx,
            idempotency_key=f"exchange:{digest}:destination",
            transaction_id=destination_tx.id,
            meta={"reference": reference, "counter_currency": frm},
        )
        source_tx.usd_amount = abs(source_entry.usd_amount)
        source_tx.fx_rate_to_usd = source_entry.fx_rate_to_usd
        source_tx.fx_rate_source = source_entry.fx_rate_source
        source_tx.fx_rate_fetched_at = source_entry.fx_rate_fetched_at
        destination_tx.usd_amount = abs(destination_entry.usd_amount)
        destination_tx.fx_rate_to_usd = destination_entry.fx_rate_to_usd
        destination_tx.fx_rate_source = destination_entry.fx_rate_source
        destination_tx.fx_rate_fetched_at = destination_entry.fx_rate_fetched_at

        if fee > 0:
            fee_entry = await post_usd_ledger_entry(
                s,
                tenant_id=tenant_id,
                user_id=user_id,
                entry_type="exchange_fee_debit",
                native_amount=-fee,
                native_currency=frm,
                fx_snapshot=source_fx,
                idempotency_key=f"exchange:{digest}:fee",
                transaction_id=source_tx.id,
                meta={"reference": reference, "fee_currency": frm},
            )
            source_tx.meta = {**meta, "fee_usd_amount": str(abs(fee_entry.usd_amount))}
        await s.commit()
    except (ValueError, IntegrityError) as exc:
        await s.rollback()
        raise HTTPException(503, "exchange accounting could not be safely recorded; no wallet change was committed") from exc

    return ConvertOut(
        from_amount=float(from_amount),
        to_amount=float(to_amount),
        rate=float(snapshot_rate),
        fee=float(fee),
        from_currency=frm,
        to_currency=to,
        reference=reference,
        transaction_id=str(source_tx.id),
    )
