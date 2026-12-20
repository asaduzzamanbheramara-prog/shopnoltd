"""Generates Traefik dynamic config from the verified service registry."""

from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token_admin
from app.services.services import SERVICES

router = APIRouter()
bearer = HTTPBearer()


async def admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token_admin(creds.credentials)


HOSTS = {
    "auth": "auth.shopnoltd.dpdns.org",
    "payment": "billing.shopnoltd.dpdns.org",
    "exchange": "billing.shopnoltd.dpdns.org",
    "domain": "domain.shopnoltd.dpdns.org",
    "notification": "shopnoltd.dpdns.org",
    "storage": "shopnoltd.dpdns.org",
    "analytics": "api.shopnoltd.dpdns.org",
    "api": "api.shopnoltd.dpdns.org",
}


@router.get("/traefik.yml")
async def traefik_config():
    """Produces Traefik dynamic config for services with verified manifests."""
    http_routers, http_services, http_middlewares = {}, {}, {}
    for svc, url in SERVICES.items():
        host = HOSTS[svc]
        rid = f"shopno-{svc}"
        http_routers[rid] = {
            "rule": f"Host(`{host}`) && PathPrefix(`/{svc}`)",
            "service": rid,
            "entryPoints": ["websecure"],
            "tls": {"certResolver": "letsencrypt"},
            "middlewares": [f"{rid}-auth"],
        }
        http_services[rid] = {"loadBalancer": {"servers": [{"url": url}]}}
        http_middlewares[f"{rid}-auth"] = {
            "forwardauth": {
                "address": "http://oauth-service.shopno-identity.svc.cluster.local:80/api/v1/verify"
            }
        }
    return {
        "http": {
            "routers": http_routers,
            "services": http_services,
            "middlewares": http_middlewares,
        },
        "generated_at": datetime.utcnow().isoformat(),
    }


@router.get("/list")
async def list_routes(user=Depends(admin)):
    return [{"service": s, "url": u, "host": HOSTS[s]} for s, u in SERVICES.items()]
