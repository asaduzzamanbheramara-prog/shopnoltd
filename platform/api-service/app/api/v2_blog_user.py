"""Authenticated blog collection routes kept ahead of public slug routing."""

import os
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.http_client import get_outbound_http_client

router = APIRouter()
bearer = HTTPBearer(auto_error=False)
SOCIAL = os.getenv("SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80").rstrip("/")


async def current_token(creds: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if creds is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return creds.credentials


async def call(request: Request, path: str, token: str):
    client = get_outbound_http_client(request)
    try:
        response = await client.get(
            f"{SOCIAL}{path}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15.0,
        )
    except httpx.RequestError as exc:
        raise HTTPException(503, "Blog service unavailable") from exc
    if response.status_code >= 400:
        try:
            detail = response.json()
        except Exception:
            detail = response.text
        raise HTTPException(response.status_code, detail)
    return response.json() if response.text else None


@router.get("/blog/mine")
async def my_blog(request: Request, token: str = Depends(current_token)):
    return await call(request, "/api/v1/blog/mine", token)


@router.get("/blog/admin")
async def admin_blog(request: Request, token: str = Depends(current_token)):
    return await call(request, "/api/v1/blog/admin", token)
