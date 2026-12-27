"""Unified browser facade for Shopnoltd AI services.

The browser talks only to api.shopnoltd.dpdns.org. Provider credentials and
AI service topology remain server-side; the user's Keycloak bearer token is
forwarded to the owning AI service for its normal authorization checks.

Cloud deployments must set SHOPNOLTD_AI_PLATFORM_URL to a cloud-reachable
AI Platform URL. Kubernetes keeps its in-cluster default when running in a
Kubernetes pod; Render must never try to resolve cluster-only DNS.
"""

import os
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import StreamingResponse

from app.core.security import verify_token

router = APIRouter()
bearer = HTTPBearer()

_configured_ai_url = (os.getenv("SHOPNOLTD_AI_PLATFORM_URL") or os.getenv("AI_PLATFORM_URL") or "").strip()
if _configured_ai_url:
    _parsed_ai_url = urlsplit(_configured_ai_url)
    if (
        _parsed_ai_url.scheme not in {"http", "https"}
        or not _parsed_ai_url.netloc
        or _parsed_ai_url.username
        or _parsed_ai_url.password
        or _parsed_ai_url.query
        or _parsed_ai_url.fragment
    ):
        raise RuntimeError("SHOPNOLTD_AI_PLATFORM_URL must be an absolute HTTP(S) base URL without credentials, query, or fragment")
    AI = _configured_ai_url.rstrip("/")
elif os.getenv("KUBERNETES_SERVICE_HOST"):
    # Preserve the existing service-discovery path only inside Kubernetes.
    AI = "http://ai-platform.shopno-platform.svc.cluster.local:80"
else:
    # Cloud runtimes (including Render) have no access to cluster-only DNS.
    AI = ""


async def raw_token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    try:
        await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc
    return creds.credentials


async def proxy_stream(request: Request, upstream_path: str, token: str):
    if not AI:
        raise HTTPException(503, "AI platform is not configured for this cloud deployment.")
    headers = {"Accept": "text/event-stream", "Authorization": f"Bearer {token}"}
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    client = httpx.AsyncClient(timeout=httpx.Timeout(120, read=None))
    try:
        upstream_request = client.build_request(
            request.method, f"{AI}{upstream_path}", headers=headers,
            params=dict(request.query_params), content=await request.body(),
        )
        upstream = await client.send(upstream_request, stream=True)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        await client.aclose()
        raise HTTPException(503, "AI service unavailable") from exc

    if upstream.status_code >= 400:
        body = await upstream.aread()
        await upstream.aclose()
        await client.aclose()
        return Response(
            content=body,
            status_code=upstream.status_code,
            media_type=upstream.headers.get("content-type", "application/json").split(";", 1)[0],
        )

    async def stream_body():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        stream_body(),
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "text/event-stream").split(";", 1)[0],
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


async def proxy(request: Request, upstream_path: str, token: str):
    if not AI:
        raise HTTPException(
            503,
            "AI platform is not configured for this cloud deployment. Set SHOPNOLTD_AI_PLATFORM_URL to the authenticated cloud AI endpoint.",
        )
    headers = {"Accept": request.headers.get("accept", "application/json"), "Authorization": f"Bearer {token}"}
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            upstream = await client.request(request.method, f"{AI}{upstream_path}", headers=headers, params=dict(request.query_params), content=await request.body())
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(503, "AI service unavailable") from exc
    return Response(content=upstream.content, status_code=upstream.status_code, media_type=upstream.headers.get("content-type", "application/json").split(";", 1)[0])


@router.api_route("/ai/inference", methods=["POST"])
async def inference(request: Request, token: str = Depends(raw_token)):
    return await proxy(request, "/api/v1/inference", token)


@router.api_route("/ai/inference/stream", methods=["POST"])
async def inference_stream(request: Request, token: str = Depends(raw_token)):
    return await proxy_stream(request, "/api/v1/inference/stream", token)


@router.api_route("/ai/inference/models", methods=["GET"])
async def inference_models(request: Request, token: str = Depends(raw_token)):
    return await proxy(request, "/api/v1/inference/models", token)


@router.api_route("/ai/providers", methods=["GET", "POST"])
@router.api_route("/ai/providers/{provider_id}", methods=["GET", "PATCH", "DELETE"])
async def providers(request: Request, provider_id: str | None = None, token: str = Depends(raw_token)):
    return await proxy(request, "/api/ai/providers" + (f"/{provider_id}" if provider_id else ""), token)


@router.api_route("/ai/providers/{provider_id}/{operation}", methods=["POST"])
async def provider_operation(request: Request, provider_id: str, operation: str, token: str = Depends(raw_token)):
    return await proxy(request, f"/api/ai/providers/{provider_id}/{operation}", token)


@router.api_route("/ai/providers/sync-all", methods=["POST"])
async def sync_all_providers(request: Request, token: str = Depends(raw_token)):
    return await proxy(request, "/api/ai/providers/sync-all", token)


@router.api_route("/ai/models", methods=["GET", "POST"])
@router.api_route("/ai/models/{model_id}", methods=["GET", "PATCH", "DELETE"])
async def models(request: Request, model_id: str | None = None, token: str = Depends(raw_token)):
    return await proxy(request, "/api/ai/models" + (f"/{model_id}" if model_id else ""), token)


@router.api_route("/connections", methods=["GET", "POST"])
@router.api_route("/connections/{connection_id}", methods=["GET", "PATCH", "DELETE"])
@router.api_route("/connections/{connection_id}/test", methods=["POST"])
@router.api_route("/connections/{connection_id}/github/repos", methods=["GET"])
@router.api_route("/connections/{connection_id}/github/file", methods=["GET"])
@router.api_route("/connections/{connection_id}/github/file", methods=["PUT"])
async def connections(request: Request, connection_id: str | None = None, token: str = Depends(raw_token)):
    suffix = f"/{connection_id}" if connection_id else ""
    path = "/api/v1/connections" + suffix
    if request.url.path.endswith("/test"):
        path += "/test"
    elif request.url.path.endswith("/github/repos"):
        path += "/github/repos"
    elif request.url.path.endswith("/github/file"):
        path += "/github/file"
    return await proxy(request, path, token)


@router.api_route("/ai/embeddings/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def embeddings(request: Request, path: str, token: str = Depends(raw_token)):
    return await proxy(request, f"/api/v1/embeddings/{path}", token)


@router.api_route("/ai/documents/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def documents(request: Request, path: str, token: str = Depends(raw_token)):
    return await proxy(request, f"/api/v1/documents/{path}", token)


@router.api_route("/ai/agents/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def agents(request: Request, path: str, token: str = Depends(raw_token)):
    return await proxy(request, f"/api/v1/agents/{path}", token)


@router.api_route("/ai/billing/{path:path}", methods=["GET", "PUT"])
async def ai_billing(request: Request, path: str, token: str = Depends(raw_token)):
    return await proxy(request, f"/api/v1/billing/{path}", token)
