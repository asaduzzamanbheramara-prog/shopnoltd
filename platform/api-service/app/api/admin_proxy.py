"""Browser-safe admin data facade.

The portal uses the unified API origin. This router exposes service-owned admin
operations without creating a generic cross-service SQL interface or bypassing
service authorization.
"""

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import verify_token

router = APIRouter()
bearer = HTTPBearer()
def _service_url(env_name: str, kubernetes_default: str) -> str:
    import os
    configured = os.getenv(env_name, "").strip().rstrip("/")
    if configured:
        return configured if configured.lower().startswith("https://") else ""
    if os.getenv("KUBERNETES_SERVICE_HOST"):
        return kubernetes_default
    return ""


PAYMENT = _service_url("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80")
SOCIAL = _service_url("SHOPNOLTD_SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80")
OAUTH = _service_url("SHOPNOLTD_OAUTH_SERVICE_URL", "http://oauth-service.shopno-identity.svc.cluster.local:80")


async def current_token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    try:
        claims = await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid authentication token") from exc
    # Every route in this facade is an administrative operation. Require an
    # authoritative realm role here as well as in downstream owning services;
    # client-scoped roles must never elevate a caller to platform admin.
    realm_roles = set(claims.get("realm_roles") or [])
    if not realm_roles.intersection({"platform_admin", "admin"}):
        raise HTTPException(status_code=403, detail="Administrator role required")
    return creds.credentials


async def proxy(request: Request, base: str, path: str, token: str, *, content: bytes | None = None):
    if not base:
        raise HTTPException(status_code=503, detail="Required cloud upstream is not configured")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    params = dict(request.query_params)
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            upstream = await client.request(
                request.method,
                f"{base}{path}",
                headers=headers,
                params=params,
                content=content if content is not None else await request.body(),
            )
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(status_code=503, detail="Admin data service unavailable") from exc
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json").split(";", 1)[0],
    )


# Identity/admin user facade. OAuth remains the owner and performs the
# authoritative admin-role check; the browser stays on the unified API origin.
@router.api_route("/users", methods=["GET", "POST"])
async def admin_users(request: Request, token: str = Depends(current_token)):
    return await proxy(request, OAUTH, "/api/v1/users", token)

@router.api_route("/users/{user_id}", methods=["PATCH", "DELETE"])
async def admin_user(request: Request, user_id: str, token: str = Depends(current_token)):
    return await proxy(request, OAUTH, f"/api/v1/users/{user_id}", token)

@router.api_route("/users/{user_id}/password-reset", methods=["POST"])
async def admin_user_password_reset(request: Request, user_id: str, token: str = Depends(current_token)):
    return await proxy(request, OAUTH, f"/api/v1/users/{user_id}/password-reset", token)


# Payment/service-owned data facade. Write routes are deliberately proxied even
# where the upstream adapter rejects generic writes, so the browser never needs
# a second origin and receives the owning service's policy response.
@router.api_route("/admin/tables", methods=["GET"])
async def admin_tables(request: Request, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, "/api/v1/admin/tables", token)


@router.api_route("/admin/tables/{name}", methods=["GET", "POST"])
async def admin_table(request: Request, name: str, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, f"/api/v1/admin/tables/{name}", token)


@router.api_route("/admin/tables/{name}/{record_id}", methods=["PUT", "DELETE"])
async def admin_table_row(request: Request, name: str, record_id: str, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, f"/api/v1/admin/tables/{name}/{record_id}", token)


@router.api_route("/admin/tables/{name}/bulk-delete", methods=["POST"])
async def admin_table_bulk_delete(request: Request, name: str, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, f"/api/v1/admin/tables/{name}/bulk-delete", token)


@router.api_route("/admin/tables/{name}/analysis", methods=["GET"])
async def admin_table_analysis(request: Request, name: str, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, f"/api/v1/admin/tables/{name}/analysis", token)


@router.api_route("/admin/tables/{name}/export", methods=["GET"])
async def admin_table_export(request: Request, name: str, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, f"/api/v1/admin/tables/{name}/export", token)


@router.api_route("/admin/tables/{name}/report", methods=["GET"])
async def admin_table_report(request: Request, name: str, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, f"/api/v1/admin/tables/{name}/report", token)

# Backward-compatible alias for older portal builds.
@router.api_route("/admin/data-reports/{name}/pdf", methods=["GET"])
async def admin_table_report_legacy(request: Request, name: str, token: str = Depends(current_token)):
    return await proxy(request, PAYMENT, f"/api/v1/admin/tables/{name}/report", token)


# Blog data facade. All browser traffic stays on api.shopnoltd.dpdns.org while
# the social service remains the owner of blog data and tenant/business rules.
@router.api_route("/admin/blog-data/schema", methods=["GET"])
async def admin_blog_schema(request: Request, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, "/api/v1/admin/blog-data/schema", token)


@router.api_route("/admin/blog-data/analysis", methods=["GET"])
async def admin_blog_analysis(request: Request, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, "/api/v1/admin/blog-data/analysis", token)


@router.api_route("/admin/blog-data/check", methods=["GET"])
async def admin_blog_check(request: Request, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, "/api/v1/admin/blog-data/check", token)


@router.api_route("/admin/blog-data/rows", methods=["GET", "POST"])
async def admin_blog_create(request: Request, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, "/api/v1/admin/blog-data/rows", token)


@router.api_route("/admin/blog-data/rows/{record_id}", methods=["PUT", "DELETE"])
async def admin_blog_row(request: Request, record_id: str, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, f"/api/v1/admin/blog-data/rows/{record_id}", token)


@router.api_route("/admin/blog-data/rows/{record_id}/publish", methods=["POST"])
async def admin_blog_publish(request: Request, record_id: str, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, f"/api/v1/admin/blog-data/rows/{record_id}/publish", token)


@router.api_route("/admin/blog-data/export", methods=["GET"])
async def admin_blog_export(request: Request, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, "/api/v1/admin/blog-data/export", token)


@router.api_route("/admin/blog-data/import/preview", methods=["POST"])
async def admin_blog_import_preview(request: Request, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, "/api/v1/admin/blog-data/import/preview", token)


@router.api_route("/admin/blog-data/import", methods=["POST"])
async def admin_blog_import(request: Request, token: str = Depends(current_token)):
    return await proxy(request, SOCIAL, "/api/v1/admin/blog-data/import", token)