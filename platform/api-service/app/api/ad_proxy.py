"""Public API facade for the Shopnoltd advertising service.

Authenticated advertiser/publisher/admin operations use the normal Keycloak
bearer token. The publisher ad-tag serve endpoint is intentionally public and
remains fail-closed until paid-serving gates are complete.
"""

import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token
from app.core.service_urls import service_url

router = APIRouter()
_UUID = r"[0-9a-fA-F-]{36}"
_PUBLIC_PATHS = re.compile(rf"serve|config|traffic/tag/{_UUID}\.js|traffic/go/{_UUID}/{_UUID}")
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
    # Only ad serving, config, the publisher tag and visitor click pages are public.
    if not _PUBLIC_PATHS.fullmatch(path) and token is None:
        raise HTTPException(401, "Authentication required")

    headers = {
        "Accept": request.headers.get("accept", "application/json"),
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    if path.startswith("traffic/go/"):
        # Visit counting needs the visitor's browser, address and country.
        for name in ("user-agent", "cf-connecting-ip", "cf-ipcountry"):
            if request.headers.get(name):
                headers[name] = request.headers[name]

    base_url = service_url("ads")
    if not base_url:
        raise HTTPException(503, "Advertising service is not configured for this cloud runtime")
    upstream_url = f"{base_url}/v1/ads/{path}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            upstream = await client.request(
                request.method,
                upstream_url,
                headers=headers,
                params=request.query_params,
                content=await request.body(),
            )
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "Advertising service unavailable") from exc

    media_type = upstream.headers.get("content-type", "application/json").split(";", 1)[0]
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=media_type,
        headers={k: upstream.headers[k] for k in ("location", "cache-control") if k in upstream.headers},
    )
