from datetime import datetime, timezone
from decimal import Decimal

import httpx
import pytest

from app.services import fx_provider


class FakeClient:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error
        self.requested_url = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def get(self, url):
        self.requested_url = url
        if self.error:
            raise self.error
        return httpx.Response(200, json=self.payload, request=httpx.Request("GET", url))


def test_usd_snapshot_is_native_and_does_not_call_provider():
    async def scenario():
        result = await fx_provider.fetch_fx_snapshot("usd")
        assert result.rate_to_usd == Decimal("1")
        assert result.source == "native-usd"
        assert result.fetched_at.tzinfo is not None

    import asyncio
    asyncio.run(scenario())


def test_live_provider_rate_is_inverted_to_native_currency_usd(monkeypatch):
    async def scenario():
        fake = FakeClient({
            "base": "USD",
            "live": True,
            "fetched_at": "2027-01-01T11:59:00Z",
            "rates": {"EUR": 0.92},
        })
        monkeypatch.setattr(fx_provider.httpx, "AsyncClient", lambda **_kwargs: fake)
        result = await fx_provider.fetch_fx_snapshot("EUR")
        assert result.rate_to_usd == Decimal("1") / Decimal("0.92")
        assert result.source == "shopnoltd-billing-engine"
        assert result.fetched_at == datetime(2027, 1, 1, 11, 59, tzinfo=timezone.utc)

    import asyncio
    asyncio.run(scenario())


def monkeypatch_client(fake):
    fx_provider.httpx.AsyncClient = lambda **_kwargs: fake


@pytest.mark.parametrize("payload", [
    {"base": "USD", "live": False, "fetched_at": "2027-01-01T11:59:00Z", "rates": {"EUR": 0.92}},
    {"base": "EUR", "live": True, "fetched_at": "2027-01-01T11:59:00Z", "rates": {"EUR": 0.92}},
    {"base": "USD", "live": True, "fetched_at": "2027-01-01T11:59:00Z", "rates": {"EUR": 0}},
    {"base": "USD", "live": True, "fetched_at": "invalid", "rates": {"EUR": 0.92}},
])
def test_invalid_or_non_live_provider_snapshots_fail_closed(monkeypatch, payload):
    async def scenario():
        fake = FakeClient(payload)
        monkeypatch.setattr(fx_provider.httpx, "AsyncClient", lambda **_kwargs: fake)
        with pytest.raises(fx_provider.FxProviderUnavailableError):
            await fx_provider.fetch_fx_snapshot("EUR")

    import asyncio
    asyncio.run(scenario())


def test_transport_failure_fails_closed(monkeypatch):
    async def scenario():
        fake = FakeClient(error=httpx.ConnectError("offline"))
        monkeypatch.setattr(fx_provider.httpx, "AsyncClient", lambda **_kwargs: fake)
        with pytest.raises(fx_provider.FxProviderUnavailableError):
            await fx_provider.fetch_fx_snapshot("EUR")

    import asyncio
    asyncio.run(scenario())


def test_multi_currency_snapshots_share_one_live_payload(monkeypatch):
    async def scenario():
        fake = FakeClient({
            "base": "USD",
            "live": True,
            "fetched_at": "2027-01-01T11:59:00Z",
            "rates": {"EUR": "0.92", "GBP": "0.80"},
        })
        monkeypatch.setattr(fx_provider.httpx, "AsyncClient", lambda **_kwargs: fake)
        result = await fx_provider.fetch_fx_snapshots(["EUR", "GBP", "USD"])
        assert result["EUR"].fetched_at == result["GBP"].fetched_at
        assert result["EUR"].fetched_at == result["USD"].fetched_at
        assert result["EUR"].rate_to_usd == Decimal("1") / Decimal("0.92")
        assert result["GBP"].rate_to_usd == Decimal("1") / Decimal("0.80")
        assert result["USD"].rate_to_usd == Decimal("1")
        assert fake.requested_url.endswith("/exchange-rates")

    import asyncio
    asyncio.run(scenario())
