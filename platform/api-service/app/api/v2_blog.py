"""Unified blog facade. Browser clients stay on the Shopnoltd API origin."""

import os
import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token
from app.core.http_client import get_outbound_http_client
from starlette.requests import Request

router = APIRouter()
bearer = HTTPBearer(auto_error=False)
SOCIAL = os.getenv("SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80").rstrip("/")


async def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if creds is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    try:
        return creds, await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc


async def call(request: Request, method: str, path: str, token: str | None = None, **kwargs):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        client = get_outbound_http_client(request)
        response = await client.request(method, f"{SOCIAL}{path}", headers=headers, timeout=15, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "Blog service unavailable") from exc
    if response.status_code >= 400:
        try:
            detail = response.json()
        except Exception:
            detail = response.text
        raise HTTPException(response.status_code, detail)
    return response.json() if response.text else None


@router.get("/blog")
async def public_blog(request: Request):
    return await call(request, "GET", "/api/v1/blog")


@router.get("/blog/saved")
async def saved_blog_posts(request: Request, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "GET", "/api/v1/blog/saved", creds.credentials)


@router.get("/blog/{slug}")
async def get_blog_post(request: Request, slug: str):
    return await call(request, "GET", f"/api/v1/blog/{slug}")


@router.get("/blog/mine")
async def my_blog(request: Request, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "GET", "/api/v1/blog/mine", creds.credentials)


@router.get("/blog/admin")
async def admin_blog(request: Request, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "GET", "/api/v1/blog/admin", creds.credentials)


@router.post("/blog")
async def create_blog_post(request: Request, body: dict, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "POST", "/api/v1/blog", creds.credentials, json=body)


@router.put("/blog/{post_id}")
async def update_blog_post(request: Request, post_id: str, body: dict, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "PUT", f"/api/v1/blog/{post_id}", creds.credentials, json=body)


@router.delete("/blog/{post_id}")
async def delete_blog_post(request: Request, post_id: str, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "DELETE", f"/api/v1/blog/{post_id}", creds.credentials)

@router.get("/blog/{slug}/shares")
async def blog_share_count(request: Request, slug: str):
    return await call(request, "GET", f"/api/v1/blog/{slug}/shares")


@router.post("/blog/{slug}/share", status_code=201)
async def share_blog_post(request: Request, slug: str, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "POST", f"/api/v1/blog/{slug}/share", creds.credentials)


@router.get("/blog/{slug}/saved")
async def blog_saved_state(request: Request, slug: str, creds: HTTPAuthorizationCredentials | None = Depends(bearer)):
    return await call(request, "GET", f"/api/v1/blog/{slug}/saved", creds.credentials if creds else None)


@router.put("/blog/{slug}/saved")
async def save_blog_post(request: Request, slug: str, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "PUT", f"/api/v1/blog/{slug}/saved", creds.credentials)


@router.delete("/blog/{slug}/saved")
async def unsave_blog_post(request: Request, slug: str, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "DELETE", f"/api/v1/blog/{slug}/saved", creds.credentials)


@router.get("/blog/{slug}/likes")
async def blog_like_status(request: Request, slug: str):
    """Public like count and optional signed-in user's like state."""
    return await call(request, "GET", f"/api/v1/blog/{slug}/likes")


@router.post("/blog/{slug}/like", status_code=201)
async def like_blog_post(request: Request, slug: str, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "POST", f"/api/v1/blog/{slug}/like", creds.credentials)


@router.delete("/blog/{slug}/like")
async def unlike_blog_post(request: Request, slug: str, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "DELETE", f"/api/v1/blog/{slug}/like", creds.credentials)


@router.get("/blog/{slug}/comments")
async def list_blog_comments(request: Request, slug: str):
    """Public comments list for a published article."""
    return await call(request, "GET", f"/api/v1/blog/{slug}/comments")


@router.post("/blog/{slug}/comments", status_code=201)
async def add_blog_comment(request: Request, slug: str, body: dict, auth=Depends(current_user)):
    creds, _ = auth
    return await call(request, "POST", f"/api/v1/blog/{slug}/comments", creds.credentials, json=body)

