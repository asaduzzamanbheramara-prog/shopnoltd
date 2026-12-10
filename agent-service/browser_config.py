"""Validated global browser configuration metadata for Shopnoltd Agent.

Country/language/time-zone metadata comes from Babel/CLDR. This module never
claims that locale emulation changes the worker's network egress IP.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from zoneinfo import available_timezones
from babel.core import get_global
from babel.localedata import locale_identifiers
from babel import Locale

_ENGLISH = Locale("en")
_TERRITORIES = _ENGLISH.territories
_TERRITORY_ZONES = get_global("territory_zones")
_LANGUAGES = _ENGLISH.languages
_TERRITORY_CURRENCIES = get_global("territory_currencies")
_TERRITORY_LANGUAGES = get_global("territory_languages")
_TIMEZONES = available_timezones()
_DEFAULT_COUNTRY = "US"
_DEFAULT_LOCALE = "en_US"
_DEFAULT_TIMEZONE = "America/New_York"
_DEFAULT_CURRENCY = "USD"
# Browser-only test location (New York City); this never changes network egress IP.
_DEFAULT_GEOLOCATION = {"latitude": 40.7128, "longitude": -74.0060}
_SUPPORTED_CURRENCIES = frozenset({
    "USD", "BDT", "EUR", "GBP", "INR", "AUD", "CAD", "SGD", "AED", "SAR",
    "JPY", "CNY", "HKD", "MYR", "THB", "IDR", "PKR", "NPR", "LKR", "QAR",
    "KWD", "OMR", "NZD", "CHF", "SEK", "NOK", "DKK", "ZAR", "TRY", "BRL",
})


def _english_name(mapping: dict, code: str) -> str:
    value = mapping.get(code, code)
    return str(value)


def _country_defaults(code: str) -> dict:
    """Return CLDR-backed market defaults without pretending GPS changes IP."""
    zones = list(dict.fromkeys(z for z in _TERRITORY_ZONES.get(code, []) if z in _TIMEZONES))
    timezone = _DEFAULT_TIMEZONE if code == "US" else (zones[0] if zones else "UTC")

    today_key = (date.today().year, date.today().month, date.today().day)

    def cldr_date_key(value):
        if value is None:
            return None
        if isinstance(value, (tuple, list)):
            parts = tuple(int(part) for part in value)
            return (parts + (1, 1, 1))[:3]
        if isinstance(value, date):
            return (value.year, value.month, value.day)
        return None

    currency = _DEFAULT_CURRENCY
    for item in _TERRITORY_CURRENCIES.get(code, []):
        if len(item) < 4:
            continue
        candidate, starts, ends, tender = item[:4]
        start_key = cldr_date_key(starts)
        end_key = cldr_date_key(ends)
        if tender and (start_key is None or start_key <= today_key) and (end_key is None or end_key >= today_key):
            if candidate in _SUPPORTED_CURRENCIES:
                currency = candidate
                break

    language_map = _TERRITORY_LANGUAGES.get(code, {})
    if isinstance(language_map, dict):
        language_rows = sorted(
            language_map.items(),
            key=lambda item: (
                item[1].get("official_status") not in {"official", "de_facto_official"},
                -(item[1].get("population_percent") or 0),
            ),
        )
        language = language_rows[0][0] if language_rows else "en"
    else:
        language = "en"
    preferred_locale = f"{language}_{code}"
    locale = preferred_locale if preferred_locale in locale_identifiers() else (
        language if language in _LANGUAGES else _DEFAULT_LOCALE
    )

    # Only publish coordinates for locations deliberately curated and tested.
    # Other countries require the user to enter a city/location manually.
    geolocation = {
        "US": {"latitude": 40.7128, "longitude": -74.0060},
        "BD": {"latitude": 23.8103, "longitude": 90.4125},
    }.get(code)
    return {
        "timezone": timezone,
        "locale": locale,
        "currency": currency,
        "geolocation_enabled": geolocation is not None,
        "latitude": (geolocation or {}).get("latitude", 0.0),
        "longitude": (geolocation or {}).get("longitude", 0.0),
    }


@lru_cache(maxsize=1)
def build_catalog() -> dict:
    countries = []
    for code, name in _TERRITORIES.items():
        if not (isinstance(code, str) and len(code) == 2 and code.isalpha()):
            continue
        zones = list(dict.fromkeys(z for z in _TERRITORY_ZONES.get(code, []) if z in _TIMEZONES))
        defaults = _country_defaults(code)
        countries.append({
            "code": code,
            "name": str(name),
            "timezones": zones,
            "default_timezone": defaults["timezone"],
            "default_locale": defaults["locale"],
            "default_currency": defaults["currency"],
            "default_geolocation_enabled": defaults["geolocation_enabled"],
            "default_latitude": defaults["latitude"],
            "default_longitude": defaults["longitude"],
        })
    countries.sort(key=lambda item: item["name"].casefold())

    languages = []
    for code, name in _LANGUAGES.items():
        if isinstance(code, str) and code.isalpha() and 2 <= len(code) <= 3:
            languages.append({"code": code, "name": str(name)})
    languages.sort(key=lambda item: item["name"].casefold())

    locales = sorted(
        item for item in locale_identifiers()
        if item and item != "root" and "_" in item
    )
    return {
        "countries": countries,
        "languages": languages,
        "locales": locales,
        "timezones": sorted(_TIMEZONES),
        "geolocation": {"default_enabled": True, "default": dict(_DEFAULT_GEOLOCATION), "note": "Browser Geolocation API override only; does not change IP or physical location."},
        "currencies": sorted(_SUPPORTED_CURRENCIES),
        "ip_routes": [
            {"id": "direct", "label": "Direct worker egress", "available": True,
             "note": "Uses the Agent Browser worker's actual outbound IP."},
            {"id": "country_proxy", "label": "Country proxy", "available": False,
             "note": "No verified country proxy endpoints are configured."},
            {"id": "dedicated_proxy", "label": "Dedicated proxy", "available": False,
             "note": "Configure and health-check a permitted proxy endpoint before use."},
        ],
        "browser_engines": [
            {"id": "chromium", "available": True, "mode": "real engine"},
            {"id": "firefox", "available": False, "mode": "not installed on current worker"},
            {"id": "webkit", "available": False, "mode": "not installed on current worker"},
        ],
        "operating_systems": [
            {"id": "linux", "available": True, "mode": "worker host"},
            {"id": "windows", "available": False, "mode": "emulation only; no Windows worker registered"},
            {"id": "macos", "available": False, "mode": "emulation only; no macOS worker registered"},
            {"id": "android", "available": False, "mode": "device emulation only; no Android executor registered"},
            {"id": "ios", "available": False, "mode": "device emulation only; no iOS executor registered"},
        ],
        "platforms": [
            {"id": "desktop", "available": True},
            {"id": "mobile", "available": False},
            {"id": "tablet", "available": False},
            {"id": "tv", "available": False},
            {"id": "browser", "available": False},
        ],
        "device_targets": [
            {"id": "shopnoltd-pc-1", "label": "Shopnoltd PC-1", "available": False,
             "kind": "self-hosted worker", "note": "Kubernetes browser worker is currently unhealthy."},
            {"id": "render", "label": "Render", "available": False,
             "kind": "cloud worker", "note": "No registered browser worker heartbeat."},
            {"id": "realme-35", "label": "Realme 35", "available": False,
             "kind": "Android device", "note": "No verified Android executor heartbeat."},
        ],
        "profiles": [
            {"id": "isolated-session", "label": "Isolated session", "available": True,
             "persistent": False, "note": "Per-user temporary context; closed after each task."},
            {"id": "persistent-encrypted", "label": "Persistent encrypted profile", "available": False,
             "persistent": True, "note": "Requires encrypted Neon-backed profile storage and key management."},
        ],
        "defaults": {
            "country": _DEFAULT_COUNTRY, "locale": _DEFAULT_LOCALE,
            "timezone": _DEFAULT_TIMEZONE, "currency": _DEFAULT_CURRENCY,
            **_country_defaults(_DEFAULT_COUNTRY),
            "ip_route": "direct", "browser_engine": "chromium",
            "operating_system": "linux", "platform": "desktop",
            "profile": "isolated-session", "mode": "auto",
        },
    }


def normalize_config(raw: dict | None) -> dict:
    """Validate a user-selected config against supported metadata and runtime limits."""
    raw = raw if isinstance(raw, dict) else {}
    catalog = build_catalog()
    country = str(raw.get("country") or _DEFAULT_COUNTRY).upper()
    country_entry = next((item for item in catalog["countries"] if item["code"] == country), None)
    if country_entry is None:
        raise ValueError("unsupported country code")

    country_defaults = _country_defaults(country)
    locale = str(raw.get("locale") or country_defaults["locale"]).replace("-", "_")
    if locale not in catalog["locales"]:
        # Accept a known language-only locale when Babel has it.
        language = locale.split("_", 1)[0]
        if language not in _LANGUAGES:
            raise ValueError("unsupported locale")
        locale = language

    timezone = str(raw.get("timezone") or country_defaults["timezone"])
    if timezone not in _TIMEZONES:
        raise ValueError("unsupported IANA timezone")

    currency = str(raw.get("currency") or country_defaults["currency"]).upper()
    if currency not in _SUPPORTED_CURRENCIES:
        raise ValueError("unsupported currency code")

    geolocation_enabled = raw.get("geolocation_enabled", country_defaults["geolocation_enabled"]) is True
    try:
        latitude = float(raw.get("latitude", country_defaults["latitude"]))
        longitude = float(raw.get("longitude", country_defaults["longitude"]))
    except (TypeError, ValueError):
        raise ValueError("geolocation coordinates must be numbers")
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("geolocation coordinates are outside valid latitude/longitude ranges")

    ip_route = str(raw.get("ip_route") or "direct")
    if ip_route != "direct":
        raise ValueError("requested IP route is not configured or verified")
    engine = str(raw.get("browser_engine") or "chromium")
    if engine != "chromium":
        raise ValueError("requested browser engine is not installed on this worker")
    os_name = str(raw.get("operating_system") or "linux").lower()
    if os_name not in {"linux", "windows", "macos", "android", "ios"}:
        raise ValueError("unsupported operating system")
    if os_name != "linux":
        raise ValueError("no real device worker is registered for the requested operating system")
    platform = str(raw.get("platform") or "desktop").lower()
    platform_ids = {item["id"] for item in catalog["platforms"]}
    if platform not in platform_ids:
        raise ValueError("unsupported platform")
    platform_entry = next(item for item in catalog["platforms"] if item["id"] == platform)
    if not platform_entry["available"]:
        raise ValueError("no verified device profile is currently available for this platform")
    profile = str(raw.get("profile") or "isolated-session")
    if profile != "isolated-session":
        raise ValueError("persistent profile storage is not configured")
    mode = str(raw.get("mode") or "auto").lower()
    if mode not in {"auto", "manual"}:
        raise ValueError("mode must be auto or manual")
    return {
        "country": country, "locale": locale, "timezone": timezone,
        "currency": currency, "ip_route": ip_route, "browser_engine": engine,
        "geolocation_enabled": geolocation_enabled, "latitude": latitude, "longitude": longitude,
        "operating_system": os_name, "platform": platform,
        "profile": profile, "mode": mode,
    }
