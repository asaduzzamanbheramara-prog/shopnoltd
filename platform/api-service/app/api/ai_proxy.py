"""Unified browser facade for Shopnoltd AI services.

The browser talks only to api.shopnoltd.dpdns.org. Provider credentials and
AI service topology remain server-side; the user's Keycloak bearer token is
forwarded to the owning AI service for its normal authorization checks.
"""

import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from starlette.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token
from app.core.http_client import get_outbound_http_client

router = APIRouter()
bearer = HTTPBearer()
# Prefer the canonical cloud variable used by Render's environment sync.
# Retain AI_PLATFORM_URL as a compatibility alias for older deployments.
_configured_ai_url = (
    os.getenv("SHOPNOLTD_AI_PLATFORM_URL")
    or os.getenv("AI_PLATFORM_URL")
    or ""
).strip()
if not _configured_ai_url and os.getenv("CLOUD_RUNTIME", "").strip().lower() not in {"1", "true", "yes", "on"}:
    _configured_ai_url = "http://ai-platform.shopno-platform.svc.cluster.local:80"
AI = _configured_ai_url.rstrip("/")


async def raw_token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    try:
        await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(401, "Invalid authentication token") from exc
    return creds.credentials


async def proxy(request: Request, upstream_path: str, token: str):
    if not AI or not AI.startswith(("http://", "https://")):
        raise HTTPException(503, "AI platform URL is not configured for this cloud runtime")
    headers = {
        "Accept": request.headers.get("accept", "application/json"),
        "Authorization": f"Bearer {token}",
    }
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]

    client = get_outbound_http_client(request)
    body = await request.body()
    url = f"{AI}{upstream_path}"
    try:
        if upstream_path == "/api/v1/inference/stream":
            outbound = client.build_request(
                request.method,
                url,
                headers=headers,
                params=request.query_params,
                content=body,
                timeout=httpx.Timeout(120.0, connect=10.0),
            )
            upstream = await client.send(outbound, stream=True)

            async def stream_upstream():
                try:
                    async for chunk in upstream.aiter_raw():
                        yield chunk
                finally:
                    await upstream.aclose()

            passthrough_headers = {
                name: upstream.headers[name]
                for name in ("content-type", "content-length", "content-encoding", "cache-control", "x-request-id")
                if name in upstream.headers
            }
            return StreamingResponse(
                stream_upstream(),
                status_code=upstream.status_code,
                headers=passthrough_headers,
            )

        upstream = await client.request(
            request.method,
            url,
            headers=headers,
            params=request.query_params,
            content=body,
            timeout=httpx.Timeout(120.0, connect=10.0),
        )
    except httpx.RequestError as exc:
        raise HTTPException(503, "AI service unavailable") from exc
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json").split(";", 1)[0],
    )

@router.api_route("/ai/inference", methods=["POST"])
async def inference(request: Request, token: str = Depends(raw_token)):
    return await proxy(request, "/api/v1/inference", token)


@router.api_route("/ai/inference/stream", methods=["POST"])
async def inference_stream(request: Request, token: str = Depends(raw_token)):
    return await proxy(request, "/api/v1/inference/stream", token)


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
