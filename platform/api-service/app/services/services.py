"""Runtime-aware upstream service health checker."""
import asyncio
import httpx
from app.core.service_urls import service_url

SERVICE_NAMES = ("auth", "payment", "billing", "exchange", "social", "messaging", "notification", "storage", "ai", "analytics")


async def health() -> dict:
    async def check(name: str):
        url = service_url(name)
        if not url:
            return name, "not_configured"
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                response = await client.get(f"{url}/healthz")
            return name, "ok" if response.status_code == 200 else f"down:{response.status_code}"
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout):
            return name, "down:unreachable"
        except httpx.HTTPError:
            return name, "down:http_error"

    results = await asyncio.gather(*(check(name) for name in SERVICE_NAMES))
    return dict(results)
