"""Public API facade for the Shopnoltd advertising service.

import httpx
Authenticated advertiser/publisher/admin operations use the normal Keycloak
bearer token. The publisher ad-tag serve endpoint is intentionally public and
remains fail-closed until paid-serving gates are complete.
"""

import os
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token
from app.core.http_client import get_outbound_http_client

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


async def raw_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> str | None:
    if credentials is None:
        return None
    try:
        await verify_token(credentials.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc
    return credentials.credentials


@router.api_route(
    "/ads/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def ads_proxy(
    request: Request,
    path: str,
    token: str | None = Depends(raw_token),
):
    # /serve and /config are the only unauthenticated public endpoints. All other
    # advertising API operations require a validated Shopnoltd JWT.
    if path not in {"serve", "config"} and token is None:
        raise HTTPException(401, "Authentication required")

    # A cloud deployment must not fall back to Kubernetes DNS or build a relative
    # URL when AD_SERVICE_URL is empty. Return a controlled 503 until configured.
    configured_url = (os.getenv("AD_SERVICE_URL") or "").strip().rstrip("/")
    if not configured_url.startswith(("http://", "https://")):
        raise HTTPException(503, "Advertising service is not configured for this cloud runtime")
    if ".svc.cluster.local" in configured_url and not os.getenv("KUBERNETES_SERVICE_HOST"):
        raise HTTPException(503, "Advertising service is not configured for this cloud runtime")

    headers = {
        "Accept": request.headers.get("accept", "application/json"),
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]

    upstream_url = f"{configured_url}/v1/ads/{path}"
    try:
        client = get_outbound_http_client(request)
            upstream = await client.request(
                request.method,
                upstream_url,
                headers=headers,
                params=request.query_params,
                content=await request.body(),
            )
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "Advertising service unavailable") from exc

    media_type = upstream.headers.get("content-type", "application/json").split(";")[0]
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=media_type,
    )
