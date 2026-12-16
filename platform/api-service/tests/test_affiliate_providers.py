import pytest
from fastapi import HTTPException

from app.api.affiliate_providers import (
    _config,
    _normalize_items,
    _require_config,
    router,
)


def test_amazon_provider_routes_are_registered():
    paths = {route.path for route in router.routes}
    assert "/affiliate/providers/amazon/status" in paths
    assert "/affiliate/providers/amazon/products" in paths


def test_amazon_config_defaults_to_us_marketplace(monkeypatch):
    for key in (
        "AMAZON_CREATORS_CLIENT_ID",
        "AMAZON_CREATORS_CLIENT_SECRET",
        "AMAZON_ASSOCIATE_TAG",
        "AMAZON_CREATORS_MARKETPLACE",
    ):
        monkeypatch.delenv(key, raising=False)

    config = _config()
    assert config["marketplace"] == "www.amazon.com"
    assert config["client_id"] == ""
    assert config["client_secret"] == ""
    assert config["partner_tag"] == ""


def test_amazon_provider_fails_closed_without_credentials(monkeypatch):
    for key in (
        "AMAZON_CREATORS_CLIENT_ID",
        "AMAZON_CREATORS_CLIENT_SECRET",
        "AMAZON_ASSOCIATE_TAG",
    ):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(HTTPException) as error:
        _require_config()

    assert error.value.status_code == 503
    assert error.value.detail["code"] == "amazon_creators_api_not_configured"


def test_amazon_provider_rejects_unverified_marketplace(monkeypatch):
    monkeypatch.setenv("AMAZON_CREATORS_CLIENT_ID", "test-client")
    monkeypatch.setenv("AMAZON_CREATORS_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("AMAZON_ASSOCIATE_TAG", "test-tag")
    monkeypatch.setenv("AMAZON_CREATORS_MARKETPLACE", "www.amazon.ca")

    with pytest.raises(HTTPException) as error:
        _require_config()

    assert error.value.status_code == 422


def test_amazon_product_normalizer_extracts_only_expected_fields():
    payload = {
        "searchResult": {
            "items": [{
                "asin": "B012345678",
                "detailPageURL": "https://www.amazon.com/dp/B012345678",
                "itemInfo": {"title": {"displayValue": "Example headphones"}},
                "images": {"primary": {"medium": {"url": "https://m.media-amazon.com/images/example.jpg"}}},
                "offersV2": {"listings": [{
                    "price": {"money": {"amount": 49.99, "currency": "USD"}}
                }]},
            }]
        }
    }

    items = _normalize_items(payload)
    assert len(items) == 1
    assert items[0] == {
        "asin": "B012345678",
        "title": "Example headphones",
        "image_url": "https://m.media-amazon.com/images/example.jpg",
        "price": {"amount": 49.99, "currency": "USD"},
        "url": "https://www.amazon.com/dp/B012345678",
    }


@pytest.mark.parametrize("url", [
    "http://www.amazon.com/dp/B012345678",
    "https://evil.example/dp/B012345678",
    "https://user:pass@www.amazon.com/dp/B012345678",
    "javascript:alert(1)",
])
def test_amazon_product_normalizer_drops_untrusted_product_urls(url):
    payload = {"searchResult": {"items": [{"asin": "B012345678", "detailPageURL": url}]}}
    assert _normalize_items(payload) == []


def test_amazon_product_normalizer_drops_untrusted_image_hosts():
    payload = {
        "searchResult": {
            "items": [{
                "detailPageURL": "https://www.amazon.com/dp/B012345678",
                "images": {"primary": {"medium": {"url": "https://evil.example/image.jpg"}}},
            }]
        }
    }
    items = _normalize_items(payload)
    assert len(items) == 1
    assert items[0]["image_url"] is None


@pytest.mark.parametrize("payload", [
    [],
    {"searchResult": []},
    {"searchResult": {"items": "not-a-list"}},
    {"searchResult": {"items": [None, "bad", 42]}},
])
def test_amazon_product_normalizer_handles_malformed_shapes(payload):
    assert _normalize_items(payload) == []


@pytest.mark.asyncio
async def test_amazon_oauth_uses_json_client_credentials(monkeypatch):
    from app.api import affiliate_providers as provider

    captured = {}

    class Response:
        status_code = 200

        def json(self):
            return {"access_token": "test-access-token", "expires_in": 3600}

    class Client:
        def __init__(self, **kwargs):
            captured["client_options"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            captured["url"] = url
            captured["request"] = kwargs
            return Response()

    monkeypatch.setattr(provider.httpx, "AsyncClient", Client)
    monkeypatch.setattr(provider, "_token_value", None)
    monkeypatch.setattr(provider, "_token_expires_at", 0.0)

    token = await provider._access_token({
        "client_id": "test-client",
        "client_secret": "test-secret",
    })

    assert token == "test-access-token"
    assert captured["url"] == provider.TOKEN_URL
    assert captured["request"]["headers"]["Content-Type"] == "application/json"
    assert captured["request"]["json"] == {
        "grant_type": "client_credentials",
        "client_id": "test-client",
        "client_secret": "test-secret",
        "scope": "creatorsapi::default",
    }
    assert "data" not in captured["request"]
