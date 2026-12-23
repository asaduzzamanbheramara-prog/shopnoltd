"""Unified-API facade for public and admin payment-account registry."""

import httpx
from app.core.security import verify_token
from app.core.http_client import get_outbound_http_client
from starlette.requests import Request
from app.core.service_urls import service_url
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

router = APIRouter()
bearer = HTTPBearer()
PAYMENT = service_url("payment")


async def token(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc
    return creds.credentials


async def proxy(request: Request, method: str, path: str, access_token: str | None = None, **kwargs):
    if not PAYMENT:
        raise HTTPException(503, "Payment service is not configured for this cloud runtime")
    headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
    try:
        client = get_outbound_http_client(request)
        response = await client.request(method, f"{PAYMENT}{path}", headers=headers, timeout=20, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "Payment service unavailable") from exc
    detail = response.text
    if response.status_code >= 400:
        try:
            detail = response.json()
        except Exception:
            pass
        raise HTTPException(response.status_code, detail)
    return response.json() if response.text else None


@router.get("/payment-accounts/public")
async def public_payment_accounts(request: Request):
    return await proxy(request, "GET", "/api/v1/payment-accounts/public")


@router.get("/admin/payment-accounts")
async def admin_payment_accounts(request: Request, access_token: str = Depends(token)):
    return await proxy(request, "GET", "/api/v1/payment-accounts/admin", access_token)


@router.post("/admin/payment-accounts", status_code=201)
async def admin_payment_account_create(request: Request, body: dict, access_token: str = Depends(token)):
    return await proxy(request, "POST", "/api/v1/payment-accounts/admin", access_token, json=body)


@router.patch("/admin/payment-accounts/{account_id}")
async def admin_payment_account_update(request: Request, account_id: str, body: dict, access_token: str = Depends(token)):
    return await proxy(request, "PATCH", f"/api/v1/payment-accounts/admin/{account_id}", access_token, json=body)


@router.delete("/admin/payment-accounts/{account_id}")
async def admin_payment_account_delete(request: Request, account_id: str, access_token: str = Depends(token)):
    return await proxy(request, "DELETE", f"/api/v1/payment-accounts/admin/{account_id}", access_token)
