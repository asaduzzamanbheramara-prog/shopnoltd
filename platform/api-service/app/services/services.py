"""Upstream service health checker."""

import asyncio
import os

import httpx

SERVICES = {
    "auth": os.getenv("OAUTH_SERVICE_URL", "http://oauth-service.shopno-identity.svc.cluster.local:80").rstrip("/"),
    "payment": os.getenv("PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80").rstrip("/"),
    "billing": os.getenv("BILLING_SERVICE_URL", "http://billing-engine.shopno-payments.svc.cluster.local:80").rstrip("/"),
    "exchange": os.getenv("EXCHANGE_SERVICE_URL", "http://exchange-service.shopno-payments.svc.cluster.local:80").rstrip("/"),
    "social": os.getenv("SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80").rstrip("/"),
    "messaging": os.getenv("MESSAGING_SERVICE_URL", "http://messaging-service.shopno-platform.svc.cluster.local:80").rstrip("/"),
    "notification": os.getenv("NOTIFICATION_SERVICE_URL", "http://notification-service.shopno-platform.svc.cluster.local:80").rstrip("/"),
    "storage": os.getenv("STORAGE_SERVICE_URL", "http://storage-service.shopno-platform.svc.cluster.local:80").rstrip("/"),
    "ai": os.getenv("AI_PLATFORM_URL", "http://ai-platform.shopno-platform.svc.cluster.local:80").rstrip("/"),
    "analytics": os.getenv("ANALYTICS_SERVICE_URL", "http://analytics-service.shopno-platform.svc.cluster.local:80").rstrip("/"),
}


async def health() -> dict:
    async def check(name, url):
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get(f"{url}/healthz")
            return name, "ok" if r.status_code == 200 else f"down:{r.status_code}"
        except Exception as e:
            return name, f"down:{e.__class__.__name__}"

    results = await asyncio.gather(*[check(n, u) for n, u in SERVICES.items()])
    return {n: s for n, s in results}
