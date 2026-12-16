"""Admin-only Amazon Creators API connector for Shopnoltd's product discovery.

Credentials are server-side environment variables only. The connector stays unavailable
until Amazon has granted Creators API access and the account supplies its own partner tag.
"""
from __future__ import annotations

import asyncio
import os
import time
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials

from app.api.affiliate import bearer, current_user, _require_admin

router = APIRouter(prefix="/affiliate/providers", tags=["affiliate-providers"])

CREATORS_API = "https://creatorsapi.amazon"
TOKEN_URL = "https://api.amazon.com/auth/o2/token"
_token_value: str | None = None
_token_expires_at = 0.0
_token_lock = asyncio.Lock()


def _config() -> dict[str, str]:
    return {
        "client_id": os.getenv("AMAZON_CREATORS_CLIENT_ID", "").strip(),
        "client_secret": os.getenv("AMAZON_CREATORS_CLIENT_SECRET", "").strip(),
        "partner_tag": os.getenv("AMAZON_ASSOCIATE_TAG", "").strip(),
        "marketplace": os.getenv("AMAZON_CREATORS_MARKETPLACE", "www.amazon.com").strip(),
    }


async def _admin(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    # Keep the provider catalog private: it is an operator tool, not a public proxy.
    return await current_user(credentials)


def _require_config() -> dict[str, str]:
    cfg = _config()
    required = ("client_id", "client_secret", "partner_tag")
    missing = [key for key in required if not cfg[key]]
    if missing:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "amazon_creators_api_not_configured",
                "message": "Amazon Creators API credentials and partner tag are not configured.",
                "missing": missing,
            },
        )
    if cfg["marketplace"] != "www.amazon.com":
        raise HTTPException(422, "This first connector release supports the US Amazon marketplace only. Configure a separate verified marketplace tag and adapter before enabling another locale.")
    return cfg


async def _access_token(cfg: dict[str, str]) -> str:
    global _token_value, _token_expires_at
    now = time.monotonic()
    if _token_value and now < _token_expires_at - 60:
        return _token_value
    async with _token_lock:
        now = time.monotonic()
        if _token_value and now < _token_expires_at - 60:
            return _token_value
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
                response = await client.post(
                    TOKEN_URL,
                    data={
                        "grant_type": "client_credentials",
                        "client_id": cfg["client_id"],
                        "client_secret": cfg["client_secret"],
                        "scope": "creatorsapi::default",
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
        except httpx.RequestError as exc:
            raise HTTPException(503, "Amazon authentication service is temporarily unavailable.") from exc
        if response.status_code != 200:
            # Never return upstream bodies: they may contain sensitive diagnostics.
            raise HTTPException(502, "Amazon Creators API authentication failed; check server-side credentials and access.")
        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(502, "Amazon returned an invalid authentication response.") from exc
        if not isinstance(payload, dict):
            raise HTTPException(502, "Amazon returned an invalid authentication response.")
        token = payload.get("access_token")
        expires_in = payload.get("expires_in", 3600)
        if not isinstance(token, str) or not token or isinstance(expires_in, bool) or not isinstance(expires_in, (int, float)) or expires_in <= 0:
            raise HTTPException(502, "Amazon returned an invalid authentication response.")
        _token_value = token
        _token_expires_at = time.monotonic() + max(60, int(expires_in))
        return token


def _normalize_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    result = payload.get("searchResult") or payload.get("itemsResult") or {}
    if not isinstance(result, dict):
        return []
    items = result.get("items") or []
    if not isinstance(items, list):
        return []
    normalized = []
    for item in items:
        if not isinstance(item, dict):
            continue
        item_info = item.get("itemInfo")
        title_info = item_info.get("title") if isinstance(item_info, dict) else None
        title = title_info.get("displayValue") if isinstance(title_info, dict) else None
        images = item.get("images")
        primary = images.get("primary") if isinstance(images, dict) else None
        medium = primary.get("medium") if isinstance(primary, dict) else None
        image = medium.get("url") if isinstance(medium, dict) else None
        offers = item.get("offersV2")
        listings = offers.get("listings") if isinstance(offers, dict) else None
        price = None
        if isinstance(listings, list) and listings and isinstance(listings[0], dict):
            listing_price = listings[0].get("price")
            money = listing_price.get("money") if isinstance(listing_price, dict) else None
            if isinstance(money, dict) and money.get("amount") is not None and money.get("currency"):
                price = {"amount": money["amount"], "currency": money["currency"]}
        url = item.get("detailPageURL")
        # Only return Amazon US product destinations; never trust arbitrary URLs.
        if not isinstance(url, str):
            continue
        destination = urlsplit(url)
        if destination.scheme != "https" or destination.hostname != "www.amazon.com" or destination.username or destination.password:
            continue
        image_url = None
        if isinstance(image, str):
            image_parts = urlsplit(image)
            if image_parts.scheme == "https" and image_parts.hostname in {"m.media-amazon.com", "images-na.ssl-images-amazon.com"} and not image_parts.username and not image_parts.password:
                image_url = image
        normalized.append({
            "asin": item.get("asin") if isinstance(item.get("asin"), str) else None,
            "title": title if isinstance(title, str) else None,
            "image_url": image_url,
            "price": price,
            "url": url,
        })
    return normalized


@router.get("/amazon/status")
async def amazon_status(user: dict = Depends(_admin)):
    _require_admin(user)
    cfg = _config()
    configured = all(cfg[key] for key in ("client_id", "client_secret", "partner_tag"))
    return {
        "provider": "amazon_creators_api",
        "configured": configured,
        "marketplace": cfg["marketplace"],
        "partner_tag_configured": bool(cfg["partner_tag"]),
        "credentials_configured": bool(cfg["client_id"] and cfg["client_secret"]),
        "note": "Amazon must separately grant Creators API eligibility; configuration alone does not grant access.",
    }


@router.get("/amazon/products")
async def search_amazon_products(
    q: str = Query(min_length=2, max_length=120),
    item_count: int = Query(default=10, ge=1, le=10),
    user: dict = Depends(_admin),
):
    _require_admin(user)
    cfg = _require_config()
    token = await _access_token(cfg)
    payload = {
        "partnerTag": cfg["partner_tag"],
        "keywords": q.strip(),
        "marketplace": cfg["marketplace"],
        "itemCount": item_count,
        "resources": [
            "images.primary.medium",
            "itemInfo.title",
            "offersV2.listings.price",
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
            response = await client.post(
                f"{CREATORS_API}/catalog/v1/searchItems",
                json=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "x-marketplace": cfg["marketplace"],
                },
            )
    except httpx.RequestError as exc:
        raise HTTPException(503, "Amazon product search is temporarily unavailable.") from exc
    if response.status_code == 403:
        raise HTTPException(
            403,
            "Amazon denied Creators API access. Confirm the account's current qualifying-sales eligibility and API approval in Associates Central.",
        )
    if response.status_code == 429:
        raise HTTPException(429, "Amazon Creators API rate limit reached. Please retry later.")
    if response.status_code != 200:
        raise HTTPException(502, f"Amazon Creators API returned HTTP {response.status_code}.")
    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(502, "Amazon Creators API returned an invalid JSON response.") from exc
    if not isinstance(data, dict):
        raise HTTPException(502, "Amazon Creators API returned an unexpected response.")
    search_result = data.get("searchResult")
    if data.get("errors") and not (isinstance(search_result, dict) and search_result.get("items")):
        raise HTTPException(502, "Amazon could not complete this product search.")
    items = _normalize_items(data)
    return {
        "provider": "amazon",
        "marketplace": cfg["marketplace"],
        "count": len(items),
        "items": items,
    }
