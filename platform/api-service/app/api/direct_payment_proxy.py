"""Unified-API facade for direct-number payment flows."""

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token
from app.core.http_client import get_outbound_http_client
from starlette.requests import Request
from app.core.service_urls import service_url

router = APIRouter()
bearer = HTTPBearer()
PAYMENT = service_url("payment")


async def token(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc
    return creds.credentials


async def proxy(request: Request, method: str, path: str, access_token: str, **kwargs):
    if not PAYMENT:
        raise HTTPException(503, "Payment service is not configured for this cloud runtime")
    try:
        client = get_outbound_http_client(request)
        response = await client.request(method, f"{PAYMENT}{path}", headers={"Authorization": f"Bearer {access_token}"}, timeout=20, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "Payment service unavailable") from exc
    detail = response.text
    if response.status_code >= 400:
        try: detail = response.json()
        except Exception: pass
        raise HTTPException(response.status_code, detail)
    return response.json() if response.text else None


@router.get("/direct-payments/accounts")
async def direct_payment_accounts(request: Request, provider: str | None = None, access_token: str = Depends(token)):
    return await proxy(request, "GET", "/api/v1/direct-payments/accounts", access_token, params={"provider": provider} if provider else None)


@router.post("/direct-payments/accounts", status_code=201)
async def direct_payment_account_create(request: Request, body: dict, access_token: str = Depends(token)):
    return await proxy(request, "POST", "/api/v1/direct-payments/accounts", access_token, json=body)


@router.get("/direct-payments/admin/submissions")
async def direct_payment_admin_submissions(request: Request, access_token: str = Depends(token)):
    return await proxy(request, "GET", "/api/v1/direct-payments/admin/submissions", access_token)


@router.post("/direct-payments/intents", status_code=201)
async def direct_payment_intent(request: Request, body: dict, access_token: str = Depends(token)):
    return await proxy(request, "POST", "/api/v1/direct-payments/intents", access_token, json=body)


@router.get("/direct-payments/intents/{intent_id}")
async def direct_payment_intent_detail(request: Request, intent_id: str, access_token: str = Depends(token)):
    return await proxy(request, "GET", f"/api/v1/direct-payments/intents/{intent_id}", access_token)


@router.post("/direct-payments/intents/{intent_id}/submit", status_code=201)
async def direct_payment_submit(request: Request, intent_id: str, body: dict, access_token: str = Depends(token)):
    return await proxy(request, "POST", f"/api/v1/direct-payments/intents/{intent_id}/submit", access_token, json=body)
