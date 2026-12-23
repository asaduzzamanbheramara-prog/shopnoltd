"""Runtime-aware upstream service health checker."""
import asyncio
import httpx
from fastapi import HTTPException, Request
from app.core.http_client import get_outbound_http_client
from app.core.service_urls import service_url

SERVICE_NAMES = ("auth", "payment", "billing", "exchange", "social", "messaging", "notification", "storage", "ai", "analytics")


async def health(request: Request) -> dict:
    client = get_outbound_http_client(request)

    async def check(name: str):
        url = service_url(name)
        if not url:
            return name, "not_configured"
        try:
            response = await client.get(f"{url}/healthz", timeout=3.0)
            return name, "ok" if response.status_code == 200 else f"down:{response.status_code}"
        except httpx.RequestError:
            return name, "down:unreachable"

    results = await asyncio.gather(*(check(name) for name in SERVICE_NAMES))
    return dict(results)
