"""Unified browser facade for paid domain operations."""

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token
from app.core.http_client import get_outbound_http_client
from app.core.service_urls import service_url

router = APIRouter()
bearer = HTTPBearer()
DOMAIN = service_url("domain")


async def token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    try:
        await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc
    return creds.credentials


async def proxy(request: Request, path: str, raw_token: str | None = None):
    if not DOMAIN:
        raise HTTPException(503, "Domain service is not configured for this cloud runtime")
    headers = {"Accept": "application/json"}
    if raw_token:
        headers["Authorization"] = f"Bearer {raw_token}"
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    if request.headers.get("idempotency-key"):
        headers["Idempotency-Key"] = request.headers["idempotency-key"]
    try:
        client = get_outbound_http_client(request)
            upstream = await client.request(
                request.method,
                f"{DOMAIN}{path}",
                headers=headers,
                params=dict(request.query_params),
                content=await request.body(),
            )
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "Domain service unavailable") from exc
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json").split(";", 1)[0],
    )


@router.api_route("/domains/check-availability", methods=["GET"])
async def check_availability(request: Request):
    return await proxy(request, "/api/v1/domains/check-availability")


@router.api_route("/domains/register", methods=["POST"])
async def register(request: Request, raw_token: str = Depends(token)):
    return await proxy(request, "/api/v1/domains/register", raw_token)


@router.api_route("/domains", methods=["GET"])
async def list_domains(request: Request, raw_token: str = Depends(token)):
    return await proxy(request, "/api/v1/domains", raw_token)


@router.api_route("/domains/{domain}", methods=["GET"])
async def get_domain(request: Request, domain: str, raw_token: str = Depends(token)):
    return await proxy(request, f"/api/v1/domains/{domain}", raw_token)


@router.api_route("/domains/{domain}/renew", methods=["POST"])
async def renew_domain(request: Request, domain: str, raw_token: str = Depends(token)):
    return await proxy(request, f"/api/v1/domains/{domain}/renew", raw_token)
