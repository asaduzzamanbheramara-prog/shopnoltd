"""Trusted live FX snapshot adapter for the payment service.

The billing engine remains the single owner of the provider API key and live
FX cache. This adapter accepts only its explicitly live USD-based snapshot and
converts provider units-per-USD into native-currency-units-to-USD rates.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx

from app.core.config import settings
from app.services.accounting_ledger import FxSnapshot


class FxProviderUnavailableError(RuntimeError):
    """Raised when no trusted live USD FX snapshot can be obtained."""


async def fetch_fx_snapshot(currency: str) -> FxSnapshot:
    code = str(currency).strip().upper()
    if code == "USD":
        return FxSnapshot(
            rate_to_usd=Decimal("1"),
            source="native-usd",
            fetched_at=datetime.now(timezone.utc),
        )
    if not 3 <= len(code) <= 8:
        raise ValueError("invalid currency code")

    base_url = settings.billing_engine_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0)) as client:
            response = await client.get(f"{base_url}/exchange-rates")
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise FxProviderUnavailableError("live FX service is unavailable") from exc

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
        units_per_usd = Decimal(str(rates[code]))
        if not units_per_usd.is_finite() or units_per_usd <= 0:
            raise ValueError("invalid rate")
        rate_to_usd = Decimal("1") / units_per_usd
    except (KeyError, InvalidOperation, TypeError, ValueError, ZeroDivisionError) as exc:
        raise FxProviderUnavailableError(f"FX service has no valid rate for {code}") from exc

    return FxSnapshot(
        rate_to_usd=rate_to_usd,
        source="shopnoltd-billing-engine",
        fetched_at=fetched_at.astimezone(timezone.utc),
    )
