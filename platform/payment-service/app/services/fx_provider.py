"""Trusted live FX snapshot adapter for the payment service.

The billing engine remains the single owner of the provider API key and live
FX cache. Multi-currency requests use one response so both legs of an exchange
are valued against the exact same transaction-time USD snapshot.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from collections.abc import Iterable

import httpx

from app.core.config import settings
from app.services.accounting_ledger import FxSnapshot


class FxProviderUnavailableError(RuntimeError):
    """Raised when no trusted live USD FX snapshot can be obtained."""


def _parse_live_payload(payload: object) -> tuple[datetime, dict]:
    if not isinstance(payload, dict) or payload.get("base") != "USD" or payload.get("live") is not True:
        raise FxProviderUnavailableError("FX service did not provide a live USD-based snapshot")
    fetched_at_raw = payload.get("fetched_at")
    rates = payload.get("rates")
    if not isinstance(fetched_at_raw, str) or not isinstance(rates, dict):
        raise FxProviderUnavailableError("FX service returned an incomplete snapshot")
    try:
        fetched_at = datetime.fromisoformat(fetched_at_raw.replace("Z", "+00:00"))
        if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
            raise ValueError("timestamp has no timezone")
    except (TypeError, ValueError) as exc:
        raise FxProviderUnavailableError("FX service returned an invalid timestamp") from exc
    return fetched_at.astimezone(timezone.utc), rates


def _snapshot_from_rates(code: str, fetched_at: datetime, rates: dict) -> FxSnapshot:
    if code == "USD":
        return FxSnapshot(Decimal("1"), "native-usd", fetched_at)
    try:
        units_per_usd = Decimal(str(rates[code]))
        if not units_per_usd.is_finite() or units_per_usd <= 0:
            raise ValueError("invalid rate")
        rate_to_usd = Decimal("1") / units_per_usd
    except (KeyError, InvalidOperation, TypeError, ValueError, ZeroDivisionError) as exc:
        raise FxProviderUnavailableError(f"FX service has no valid rate for {code}") from exc
    return FxSnapshot(rate_to_usd, "shopnoltd-billing-engine", fetched_at)


async def fetch_fx_snapshots(currencies: Iterable[str]) -> dict[str, FxSnapshot]:
    """Fetch requested currencies from one live billing-engine USD snapshot."""
    codes = {str(currency).strip().upper() for currency in currencies}
    if not codes:
        raise ValueError("at least one currency is required")
    if any(not 3 <= len(code) <= 8 for code in codes):
        raise ValueError("invalid currency code")
    non_usd = codes - {"USD"}
    if not non_usd:
        now = datetime.now(timezone.utc)
        return {"USD": FxSnapshot(Decimal("1"), "native-usd", now)}

    base_url = settings.billing_engine_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0)) as client:
            response = await client.get(f"{base_url}/exchange-rates")
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise FxProviderUnavailableError("live FX service is unavailable") from exc

    fetched_at, rates = _parse_live_payload(payload)
    return {code: _snapshot_from_rates(code, fetched_at, rates) for code in codes}


async def fetch_fx_snapshot(currency: str) -> FxSnapshot:
    code = str(currency).strip().upper()
    return (await fetch_fx_snapshots([code]))[code]
