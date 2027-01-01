"""
Live currency exchange rates with explicit freshness metadata.

Cached rates remain available for display when the provider is temporarily
unavailable, but currency conversion is fail-closed unless the USD-based rate
snapshot is fresh. This prevents stale/static fallback rates from being used
to quote a financial conversion.
"""

import time
from datetime import datetime, timezone

import requests

from app import config

_FALLBACK_RATES = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "BDT": 109.5,
    "INR": 83.2,
    "JPY": 149.5,
    "CNY": 7.24,
    "AUD": 1.52,
    "CAD": 1.37,
    "SGD": 1.34,
    "MYR": 4.72,
    "PKR": 278.5,
    "LKR": 308.0,
    "NPR": 133.0,
    "AED": 3.67,
    "SAR": 3.75,
}

CURRENCY_INFO = {
    "USD": {"name": "US Dollar", "symbol": "$", "flag": "\U0001f1fa\U0001f1f8"},
    "EUR": {"name": "Euro", "symbol": "\u20ac", "flag": "\U0001f1ea\U0001f1fa"},
    "GBP": {"name": "British Pound", "symbol": "\u00a3", "flag": "\U0001f1ec\U0001f1e7"},
    "BDT": {"name": "Bangladeshi Taka", "symbol": "\u09f3", "flag": "\U0001f1e7\U0001f1e9"},
    "INR": {"name": "Indian Rupee", "symbol": "\u20b9", "flag": "\U0001f1ee\U0001f1f3"},
    "JPY": {"name": "Japanese Yen", "symbol": "\u00a5", "flag": "\U0001f1ef\U0001f1f5"},
    "CNY": {"name": "Chinese Yuan", "symbol": "\u00a5", "flag": "\U0001f1e8\U0001f1f3"},
    "AUD": {"name": "Australian Dollar", "symbol": "A$", "flag": "\U0001f1e6\U0001f1fa"},
    "CAD": {"name": "Canadian Dollar", "symbol": "C$", "flag": "\U0001f1e8\U0001f1e6"},
    "SGD": {"name": "Singapore Dollar", "symbol": "S$", "flag": "\U0001f1f8\U0001f1ec"},
}

_cache = {"rates": dict(_FALLBACK_RATES), "fetched_at": None, "live": False}


class FXRateUnavailableError(RuntimeError):
    """Raised when a financial conversion has no fresh live FX snapshot."""


def _fetch_live_rates() -> dict:
    resp = requests.get(
        "https://openexchangerates.org/api/latest.json",
        params={"app_id": config.EXCHANGE_RATE_API_KEY, "base": "USD"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    rates = data.get("rates")
    if not isinstance(rates, dict) or not rates:
        raise ValueError("FX provider returned an invalid rates payload.")
    normalized = {"USD": 1.0}
    for currency, value in rates.items():
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            continue
        if numeric > 0:
            normalized[str(currency).upper()] = numeric
    if len(normalized) == 1:
        raise ValueError("FX provider returned no usable currency rates.")
    return normalized


def get_rates() -> dict:
    """Return rates plus live/freshness metadata; stale rates are display-only."""
    if not config.EXCHANGE_RATE_LIVE_ENABLED:
        return {
            "rates": dict(_cache["rates"]),
            "live": False,
            "fetched_at": None,
            "stale": True,
            "stale_since": None,
            "note": "Live FX is not configured; cached reference rates are display-only.",
        }

    now = time.time()
    fetched_at = _cache["fetched_at"]
    stale = fetched_at is None or (now - fetched_at) > config.EXCHANGE_RATE_CACHE_SECONDS
    if stale:
        try:
            live_rates = _fetch_live_rates()
            _cache["rates"] = live_rates
            _cache["fetched_at"] = time.time()
            _cache["live"] = True
            fetched_at = _cache["fetched_at"]
            stale = False
        except Exception:
            # Preserve the last snapshot for display, never for financial conversion.
            stale = True

    fresh = bool(_cache["live"] and fetched_at is not None and not stale)
    return {
        "rates": dict(_cache["rates"]),
        "live": fresh,
        "fetched_at": datetime.fromtimestamp(fetched_at, timezone.utc).isoformat() if fetched_at else None,
        "stale": not fresh,
        "stale_since": (
            datetime.fromtimestamp(fetched_at + config.EXCHANGE_RATE_CACHE_SECONDS, timezone.utc).isoformat()
            if fetched_at and not fresh else None
        ),
        "note": None if fresh else "FX snapshot is stale or unavailable; conversion is disabled until a fresh rate is fetched.",
    }


def convert_currency(amount: float, from_curr: str, to_curr: str):
    from_curr = from_curr.upper()
    to_curr = to_curr.upper()
    if from_curr == to_curr:
        return round(float(amount), 2), 1.0

    data = get_rates()
    if not data["live"]:
        raise FXRateUnavailableError(
            "A fresh live USD-based exchange-rate snapshot is unavailable. Please retry later."
        )
    rates = data["rates"]
    if from_curr not in rates or to_curr not in rates:
        raise ValueError(f"Unsupported currency: {from_curr} or {to_curr}")
    usd_amount = float(amount) / rates[from_curr]
    converted = usd_amount * rates[to_curr]
    rate = rates[to_curr] / rates[from_curr]
    return round(converted, 2), round(rate, 8)
