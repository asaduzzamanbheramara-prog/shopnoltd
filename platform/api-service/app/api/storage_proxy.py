"""Unified browser facade for authenticated storage mutations and reads."""

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token
from app.core.http_client import get_outbound_http_client
from app.core.service_urls import service_url

router = APIRouter()
bearer = HTTPBearer()
STORAGE = service_url("storage")


async def token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    try:
        await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc
    return creds.credentials


@router.api_route("/storage/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def storage(request: Request, path: str, raw_token: str = Depends(token)):
    if not STORAGE:
        raise HTTPException(503, "Storage service is not configured for this cloud runtime")
    headers = {"Accept": request.headers.get("accept", "application/json"), "Authorization": f"Bearer {raw_token}"}
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    try:
        client = get_outbound_http_client(request)
        upstream = await client.request(
            request.method,
            f"{STORAGE}/api/v1/{path}",
            headers=headers,
            params=dict(request.query_params),
            content=await request.body(),
            timeout=httpx.Timeout(60.0, connect=10.0),
        )
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "Storage service unavailable") from exc
    return Response(content=upstream.content, status_code=upstream.status_code, media_type=upstream.headers.get("content-type", "application/json").split(";", 1)[0])
