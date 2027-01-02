"""Safe, transaction-scoped USD accounting ledger posting primitives.

Callers must include this helper in the same AsyncSession transaction as the
wallet/transaction mutation. This module deliberately never commits or rolls
back. A unique-constraint race is allowed to raise IntegrityError so the
caller can roll back the *whole* financial operation and retry from its
idempotency boundary.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import AccountingLedgerEntry


USD_QUANTUM = Decimal("0.00000001")
RATE_QUANTUM = Decimal("0.000000000001")


@dataclass(frozen=True)
class FxSnapshot:
    """Trusted FX quote where 1 native-currency unit equals rate USD."""

    rate_to_usd: Decimal
    source: str
    fetched_at: datetime


def _decimal(value, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a finite decimal") from exc
    if not result.is_finite():
        raise ValueError(f"{field} must be a finite decimal")
    return result


def validate_fx_snapshot(
    currency: str,
    snapshot: FxSnapshot,
    *,
    now: datetime | None = None,
    max_age_seconds: int = 3600,
) -> tuple[Decimal, str, datetime]:
    """Validate and normalize a transaction-time USD FX snapshot.

    USD-native entries use a synthetic 1:1 snapshot. All other currencies
    require a positive, timezone-aware, fresh quote. Future-dated quotes fail.
    """
    code = str(currency).strip().upper()
    if not 3 <= len(code) <= 8:
        raise ValueError("invalid native currency code")
    if max_age_seconds < 0:
        raise ValueError("max_age_seconds cannot be negative")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    rate = _decimal(snapshot.rate_to_usd, "FX rate")
    if rate <= 0:
        raise ValueError("FX rate must be greater than zero")
    if not snapshot.source or len(snapshot.source.strip()) > 64:
        raise ValueError("FX source is required and must be at most 64 characters")
    fetched_at = snapshot.fetched_at
    if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
        raise ValueError("FX fetched_at must be timezone-aware")
    age = (current - fetched_at).total_seconds()
    if age < 0:
        raise ValueError("FX snapshot cannot be future-dated")
    if code == "USD":
        if rate != Decimal("1"):
            raise ValueError("USD-native accounting rate must equal 1")
        if snapshot.source != "native-usd":
            raise ValueError("USD-native accounting must use native-usd source")
    elif age > max_age_seconds:
        raise ValueError("FX snapshot is stale")

    return rate.quantize(RATE_QUANTUM), snapshot.source.strip(), fetched_at.astimezone(timezone.utc)


async def post_usd_ledger_entry(
    session: AsyncSession,
    *,
    tenant_id: str,
    user_id: str,
    entry_type: str,
    native_amount: Decimal,
    native_currency: str,
    fx_snapshot: FxSnapshot,
    idempotency_key: str,
    transaction_id: UUID | None = None,
    meta: dict | None = None,
    now: datetime | None = None,
    max_age_seconds: int = 3600,
) -> AccountingLedgerEntry:
    """Add one immutable USD snapshot entry without committing the transaction.

    Replays with an identical payload return the existing row. Reusing a key
    for different financial data raises ValueError. The database unique index
    is the final concurrency guard; on a race the caller must roll back and
    retry the entire surrounding financial operation.
    """
    if not tenant_id or len(tenant_id) > 64:
        raise ValueError("tenant_id is required and must be at most 64 characters")
    if not user_id or len(user_id) > 64:
        raise ValueError("user_id is required and must be at most 64 characters")
    if not entry_type or len(entry_type) > 32:
        raise ValueError("entry_type is required and must be at most 32 characters")
    if not idempotency_key or len(idempotency_key) > 128:
        raise ValueError("idempotency_key is required and must be at most 128 characters")
    amount = _decimal(native_amount, "native_amount")
    if amount == 0:
        raise ValueError("zero-value ledger entries are not allowed")
    currency = str(native_currency).strip().upper()
    rate, source, fetched_at = validate_fx_snapshot(
        currency, fx_snapshot, now=now, max_age_seconds=max_age_seconds
    )
    usd_amount = (amount * rate).quantize(USD_QUANTUM, rounding=ROUND_HALF_EVEN)
    if usd_amount == 0:
        raise ValueError("native amount rounds to zero USD")

    existing = await session.scalar(
        select(AccountingLedgerEntry).where(
            AccountingLedgerEntry.tenant_id == tenant_id,
            AccountingLedgerEntry.idempotency_key == idempotency_key,
        )
    )
    expected = (
        user_id, transaction_id, entry_type, amount, currency, usd_amount,
        rate, source, fetched_at, meta or {},
    )
    if existing is not None:
        actual = (
            existing.user_id, existing.transaction_id, existing.entry_type,
            Decimal(str(existing.native_amount)), existing.native_currency,
            Decimal(str(existing.usd_amount)), Decimal(str(existing.fx_rate_to_usd)),
            existing.fx_rate_source, existing.fx_rate_fetched_at, existing.meta or {},
        )
        if actual != expected:
            raise ValueError("ledger idempotency key was already used for a different payload")
        return existing

    entry = AccountingLedgerEntry(
        tenant_id=tenant_id,
        user_id=user_id,
        transaction_id=transaction_id,
        entry_type=entry_type,
        native_amount=amount,
        native_currency=currency,
        usd_amount=usd_amount,
        fx_rate_to_usd=rate,
        fx_rate_source=source,
        fx_rate_fetched_at=fetched_at,
        idempotency_key=idempotency_key,
        meta=meta or {},
    )
    session.add(entry)
    await session.flush()
    return entry
