"""Upstream service health checker."""

import asyncio

import httpx

from app.core.upstreams import service_url

SERVICES = {
    "auth": service_url("SHOPNOLTD_OAUTH_SERVICE_URL", "http://oauth-service.shopno-identity.svc.cluster.local:80"),
    "payment": service_url("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80"),
    "billing": service_url("SHOPNOLTD_BILLING_SERVICE_URL", "http://billing-engine.shopno-payments.svc.cluster.local:80"),
    "exchange": service_url("SHOPNOLTD_EXCHANGE_SERVICE_URL", "http://exchange-service.shopno-payments.svc.cluster.local:80"),
    "social": service_url("SHOPNOLTD_SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80"),
    "messaging": service_url("SHOPNOLTD_MESSAGING_SERVICE_URL", "http://messaging-service.shopno-platform.svc.cluster.local:80"),
    "notification": service_url("SHOPNOLTD_NOTIFICATION_SERVICE_URL", "http://notification-service.shopno-platform.svc.cluster.local:80"),
    "storage": service_url("SHOPNOLTD_STORAGE_SERVICE_URL", "http://storage-service.shopno-platform.svc.cluster.local:80"),
    "ai": service_url("SHOPNOLTD_AI_SERVICE_URL", "http://ai-platform.shopno-platform.svc.cluster.local:80"),
    "analytics": service_url("SHOPNOLTD_ANALYTICS_SERVICE_URL", "http://analytics-service.shopno-platform.svc.cluster.local:80"),
}


async def health() -> dict:
    async def check(name, url):
        if not url:
            return name, "not_configured"
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get(f"{url}/healthz")
            return name, "ok" if r.status_code == 200 else f"down:{r.status_code}"
        except Exception as e:
            return name, f"down:{e.__class__.__name__}"

    results = await asyncio.gather(*[check(n, u) for n, u in SERVICES.items()])
    return {n: s for n, s in results}
