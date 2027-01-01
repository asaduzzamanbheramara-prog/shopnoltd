import importlib
import os
import sys
import time
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import config, fx


@pytest.fixture(autouse=True)
def reset_fx_cache():
    fx._cache.update({"rates": dict(fx._FALLBACK_RATES), "fetched_at": None, "live": False})
    yield
    fx._cache.update({"rates": dict(fx._FALLBACK_RATES), "fetched_at": None, "live": False})


def test_conversion_fails_closed_when_live_fx_is_not_configured(monkeypatch):
    monkeypatch.setattr(config, "EXCHANGE_RATE_LIVE_ENABLED", False)
    with pytest.raises(fx.FXRateUnavailableError):
        fx.convert_currency(10, "USD", "BDT")


def test_same_currency_conversion_does_not_require_fx(monkeypatch):
    monkeypatch.setattr(config, "EXCHANGE_RATE_LIVE_ENABLED", False)
    assert fx.convert_currency(10.129, "USD", "USD") == (10.13, 1.0)


def test_fresh_live_rates_allow_conversion(monkeypatch):
    monkeypatch.setattr(config, "EXCHANGE_RATE_LIVE_ENABLED", True)
    monkeypatch.setattr(config, "EXCHANGE_RATE_CACHE_SECONDS", 3600)
    monkeypatch.setattr(fx, "_fetch_live_rates", lambda: {"USD": 1.0, "BDT": 120.0})
    converted, rate = fx.convert_currency(2, "USD", "BDT")
    assert converted == 240.0
    assert rate == 120.0
    assert fx.get_rates()["live"] is True


def test_expired_cache_is_not_marked_live_after_refresh_failure(monkeypatch):
    monkeypatch.setattr(config, "EXCHANGE_RATE_LIVE_ENABLED", True)
    monkeypatch.setattr(config, "EXCHANGE_RATE_CACHE_SECONDS", 1)
    fx._cache.update({"rates": {"USD": 1.0, "BDT": 120.0}, "fetched_at": time.time() - 5, "live": True})
    with patch.object(fx, "_fetch_live_rates", side_effect=RuntimeError("provider down")):
        data = fx.get_rates()
        assert data["live"] is False
        assert data["stale"] is True
        with pytest.raises(fx.FXRateUnavailableError):
            fx.convert_currency(2, "USD", "BDT")


def test_invalid_live_rates_are_rejected(monkeypatch):
    monkeypatch.setattr(config, "EXCHANGE_RATE_LIVE_ENABLED", True)
    with patch("app.fx.requests.get") as get:
        get.return_value.raise_for_status.return_value = None
        get.return_value.json.return_value = {"rates": {"BDT": -1, "EUR": "bad"}}
        with pytest.raises(ValueError):
            fx._fetch_live_rates()
