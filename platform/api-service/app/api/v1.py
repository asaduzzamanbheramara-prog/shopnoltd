"""Versioned REST facade that aggregates downstream services."""

import asyncio
import httpx
import hmac
import os
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import Response

from app.core.financial_registry import GATEWAY_REGISTRY, PAYOUT_PROVIDERS
from app.core.security import verify_token
from app.core.service_urls import service_url
from app.core.connections_overview import build_connections_overview

router = APIRouter()
bearer = HTTPBearer()
SOCIAL = service_url("social")
AUTOMATION_TOKEN = os.getenv("SHOPNOLTD_INTERNAL_AUTOMATION_TOKEN", "")
N8N_ACTION_TOKEN = os.getenv("SHOPNOLTD_N8N_ACTION_TOKEN", "")
N8N_BLOG_DRAFT_TOKEN = os.getenv("SHOPNOLTD_N8N_BLOG_DRAFT_TOKEN", "")
MESSAGING = service_url("messaging")
MEET = service_url("meet")
LIVE = service_url("live")
EXCHANGE = service_url("exchange")
PAYMENT = service_url("payment")
OAUTH = service_url("auth")


async def omnichannel_user_token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    """Authenticate ordinary JWTs; never accept the automation token here."""
    token = creds.credentials
    try:
        await verify_token(token)
    except Exception as e:
        raise HTTPException(status_code=401, detail="Invalid authentication token") from e
    return token


async def omnichannel_registration_token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    """Permit the internal token only for connection registration."""
    token = creds.credentials
    if AUTOMATION_TOKEN and hmac.compare_digest(token, AUTOMATION_TOKEN):
        return token
    return await omnichannel_user_token(creds)


async def omnichannel_action_token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    """Allow a separately scoped n8n credential to enqueue actions only."""
    token = creds.credentials
    if N8N_ACTION_TOKEN and hmac.compare_digest(token, N8N_ACTION_TOKEN):
        return token
    return await omnichannel_user_token(creds)


async def blog_draft_token(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    """Allow a separately scoped n8n credential to create drafts only."""
    token = creds.credentials
    if N8N_BLOG_DRAFT_TOKEN and hmac.compare_digest(token, N8N_BLOG_DRAFT_TOKEN):
        return token
    return await omnichannel_user_token(creds)


async def user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        return await verify_token(creds.credentials)
    except Exception as e:
        raise HTTPException(status_code=401, detail="Invalid authentication token") from e


async def _request_upstream(method: str, url: str, timeout: float, headers: dict | None = None, **kw):
    """Retry only safe reads when an upstream gateway is briefly unavailable.

    Never replay POST/PATCH/PUT/DELETE requests: callers may be performing
    financial or other state-changing operations. Authentication and ordinary
    application errors are returned immediately without retry.
    """
    retryable = method.upper() in {"GET", "HEAD", "OPTIONS"}
    attempts = 3 if retryable else 1
    for attempt in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.request(method, url, headers=headers, **kw)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError):
            if not retryable or attempt + 1 >= attempts:
                raise
            await asyncio.sleep(0.25 * (2 ** attempt))
            continue
        if response.status_code not in {502, 503, 504} or attempt + 1 >= attempts:
            return response
        await asyncio.sleep(0.25 * (2 ** attempt))
    raise RuntimeError("Upstream request retry loop ended unexpectedly")


async def call(method: str, url: str, user_token: str, **kw):
    # Fail closed for missing or malformed upstream URLs before calling httpx.
    if not url or not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=503, detail="Required upstream service URL is missing or invalid for this runtime")
    if ".svc.cluster.local" in url and not os.getenv("KUBERNETES_SERVICE_HOST"):
        raise HTTPException(status_code=503, detail="Required upstream service is not configured for this cloud runtime")
    headers = {"Authorization": f"Bearer {user_token}"}
    try:
        r = await _request_upstream(method, url, timeout=20, headers=headers, **kw)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
        raise HTTPException(status_code=503, detail="Downstream service unavailable") from e
    if r.status_code >= 400:
        detail = r.text
        try:
            detail = r.json()
        except Exception:
            pass
        raise HTTPException(status_code=r.status_code, detail=detail)
    return r.json() if r.text else None


async def public_call(method: str, url: str, **kw):
    # Public downstream requests must fail closed before httpx sees a malformed URL.
    if not url or not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=503, detail="Required upstream service URL is missing or invalid for this runtime")
    if ".svc.cluster.local" in url and not os.getenv("KUBERNETES_SERVICE_HOST"):
        raise HTTPException(status_code=503, detail="Required upstream service is not configured for this runtime")
    try:
        r = await _request_upstream(method, url, timeout=10, **kw)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
        raise HTTPException(status_code=503, detail="Downstream service unavailable") from e
    if r.status_code >= 400:
        detail = r.text
        try:
            detail = r.json()
        except Exception:
            pass
        raise HTTPException(status_code=r.status_code, detail=detail)
    return r.json() if r.text else None


def _verified_profile(claims: dict) -> dict:
    """Return the signed-in identity from verified OIDC claims.

    The cloud API has no separately deployed OAuth profile service yet, so
    identity bootstrap must not depend on an empty OAUTH_SERVICE_URL.
    This deliberately returns only claims signed by the configured issuer;
    it does not fabricate database-backed profile or financial data.
    """
    raw_roles = set(claims.get("roles", []) or [])
    raw_roles.update((claims.get("realm_access") or {}).get("roles", []) or [])
    raw_roles.update((claims.get("realm_roles") or []))
    return {
        "id": claims.get("sub"),
        "sub": claims.get("sub"),
        "email": claims.get("email"),
        "username": claims.get("preferred_username"),
        "name": claims.get("name"),
        "tenant_id": claims.get("tenant_id") or claims.get("tenantId") or "default",
        "roles": sorted(raw_roles),
        "email_verified": bool(claims.get("email_verified", False)),
    }


@router.get("/me")
async def me(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return _verified_profile(await verify_token(creds.credentials))


@router.get("/users/me")
async def users_me(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return _verified_profile(await verify_token(creds.credentials))


@router.get("/wallets")
async def wallets(creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("GET", f"{PAYMENT}/api/v1/wallets", creds.credentials)


@router.get("/wallets/{currency}")
async def payment_wallet(currency: str, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("GET", f"{PAYMENT}/api/v1/wallets/{currency.upper()}", creds.credentials)


@router.get("/wallets/{currency}/ledger")
async def payment_wallet_ledger(currency: str, limit: int = Query(50, ge=1, le=200), creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{PAYMENT}/api/v1/wallets/{currency.upper()}/ledger", creds.credentials, params={"limit": limit})


@router.get("/wallet")
async def wallet(creds: HTTPAuthorizationCredentials = Depends(bearer), currency: str = Query("BDT")): return await call("GET", f"{PAYMENT}/api/v1/wallets/{currency.upper()}", creds.credentials)


@router.get("/wallet/ledger")
async def wallet_ledger(creds: HTTPAuthorizationCredentials = Depends(bearer), currency: str = Query("BDT"), limit: int = Query(50, ge=1, le=200)):
    return await call("GET", f"{PAYMENT}/api/v1/wallets/{currency.upper()}/ledger", creds.credentials, params={"limit": limit})


@router.get("/transactions")
async def transactions(creds: HTTPAuthorizationCredentials = Depends(bearer), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return await call("GET", f"{PAYMENT}/api/v1/transactions", creds.credentials, params={"limit": limit, "offset": offset})


@router.get("/billing/gateways")
async def billing_gateways(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    methods = await call("GET", f"{PAYMENT}/api/v1/methods", creds.credentials)
    items = methods.get("methods", []) if isinstance(methods, dict) else []
    try:
        manual_accounts = await public_call("GET", f"{PAYMENT}/api/v1/payment-accounts/public")
    except HTTPException:
        # Native gateways remain visible if the optional manual-account
        # registry is temporarily unavailable; manual methods fail closed.
        manual_accounts = []
    if not isinstance(manual_accounts, list):
        manual_accounts = []

    gateways = []
    for item in items:
        method = item.get("id") or item.get("name")
        meta = GATEWAY_REGISTRY.get(method)
        # Payout-only integrations are returned separately, never as checkout
        # gateways (for example, Payoneer).
        if not meta:
            continue
        enabled = bool(item.get("enabled", False))
        integration = meta.get("integration", "unknown")
        currencies = item.get("currencies") or meta.get("currencies", [])
        account_configured = integration == "manual" and any(
            account.get("provider") == method
            and str(account.get("currency", "")).upper() in {str(c).upper() for c in currencies}
            and account.get("status") == "active"
            for account in manual_accounts
            if isinstance(account, dict)
        )
        available = enabled and (
            integration == "native"
            or (integration == "manual" and account_configured)
        )
        gateways.append({
            "name": method, "id": method,
            "display_name": item.get("display_name") or meta.get("name") or str(method).replace("_", " ").title(),
            "enabled": enabled, "available": available,
            "credentials_configured": bool(item.get("credentials_configured", False)) if integration != "manual" else False,
            "account_configured": account_configured,
            "integration": integration,
            "capabilities": meta.get("capabilities", []),
            "currencies": currencies,
            "payment_methods": meta.get("payment_methods", []),
            "notes": meta.get("notes"),
        })
    return {"gateways": gateways, "payout_providers": PAYOUT_PROVIDERS}


@router.get("/currencies")
async def currencies(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    methods = await call("GET", f"{PAYMENT}/api/v1/methods", creds.credentials)
    items = methods.get("methods", []) if isinstance(methods, dict) else []
    available = sorted({str(c).upper() for item in items if item.get("enabled", True) for c in item.get("currencies", [])})
    return {"currencies": available}


@router.get("/methods")
async def payment_methods(creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("GET", f"{PAYMENT}/api/v1/methods", creds.credentials)


@router.post("/deposits")
async def payment_deposit(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("POST", f"{PAYMENT}/api/v1/deposits", creds.credentials, json=body)


@router.get("/deposits/{tx_id}")
async def payment_deposit_detail(tx_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("GET", f"{PAYMENT}/api/v1/deposits/{tx_id}", creds.credentials)


@router.post("/withdrawals")
async def payment_withdrawal(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("POST", f"{PAYMENT}/api/v1/withdrawals", creds.credentials, json=body)


@router.post("/transfers")
async def payment_transfer(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("POST", f"{PAYMENT}/api/v1/transfers", creds.credentials, json=body)


@router.get("/exchanges/rate")
async def payment_exchange_rate(from_currency: str, to_currency: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{PAYMENT}/api/v1/exchanges/rate", creds.credentials, params={"from_currency": from_currency.upper(), "to_currency": to_currency.upper()})


@router.post("/exchanges/convert")
async def payment_exchange_convert(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    payload = dict(body)
    payload["from_currency"] = str(payload.get("from_currency", "")).upper()
    payload["to_currency"] = str(payload.get("to_currency", "")).upper()
    if not payload["from_currency"] or not payload["to_currency"] or payload.get("amount") is None:
        raise HTTPException(status_code=422, detail="from_currency, to_currency and amount are required")
    if not payload.get("idempotency_key"):
        raise HTTPException(status_code=422, detail="idempotency_key is required")
    return await call("POST", f"{PAYMENT}/api/v1/exchanges/convert", creds.credentials, json=payload)


@router.get("/connections/overview")
async def connections_overview(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    """Aggregate the signed-in user's existing platform connection data.

    The social service remains the source of truth for provider readiness,
    capabilities, and owner/tenant-scoped connections. This endpoint never
    returns OAuth secrets or widens the downstream authorization scope.
    """
    token = await omnichannel_user_token(creds)
    # Fetch each user-scoped section independently. A temporary failure in one
    # social-service endpoint must not blank the entire Connections workspace.
    requests = {
        "providers": call("GET", f"{SOCIAL}/api/v1/omnichannel/providers", token),
        "connections": call("GET", f"{SOCIAL}/api/v1/omnichannel/connections", token),
        "capabilities": call("GET", f"{SOCIAL}/api/v1/omnichannel/capabilities", token),
    }
    results = await asyncio.gather(*requests.values(), return_exceptions=True)
    payload = {}
    component_status = {}
    for name, result in zip(requests, results):
        if isinstance(result, HTTPException) and result.status_code in {401, 403}:
            # Never turn an authorization failure into a successful partial
            # response; doing so could hide revoked or mismatched user access.
            raise result
        if isinstance(result, Exception):
            payload[name] = []
            component_status[name] = "unavailable"
        else:
            payload[name] = result
            component_status[name] = "available"

    overview = build_connections_overview(
        payload["providers"], payload["connections"], payload["capabilities"]
    )
    overview["health"] = {
        "status": "healthy" if all(v == "available" for v in component_status.values()) else "degraded",
        "components": component_status,
    }
    return overview


@router.get("/omnichannel/oauth/authorize-url/{provider}/{platform}")
async def omnichannel_oauth_authorize_url(provider: str, platform: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    """Return the provider authorization URL to an authenticated dashboard client."""
    token = await omnichannel_user_token(creds)
    return await call(
        "GET",
        f"{SOCIAL}/api/v1/omnichannel/oauth/authorize-url/{provider}/{platform}",
        token,
    )


@router.get("/omnichannel/oauth/start/{provider}/{platform}")
async def omnichannel_oauth_start(provider: str, platform: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    if not SOCIAL or not SOCIAL.startswith(("http://", "https://")):
        raise HTTPException(status_code=503, detail="Social service URL is missing or invalid for this runtime")
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            r = await client.get(
                f"{SOCIAL}/api/v1/omnichannel/oauth/start/{provider}/{platform}",
                headers={"Authorization": f"Bearer {token}"},
            )
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as e:
        raise HTTPException(status_code=503, detail="Downstream service unavailable") from e
    if r.status_code >= 400:
        detail = r.text
        try:
            detail = r.json()
        except Exception:
            pass
        raise HTTPException(status_code=r.status_code, detail=detail)
    location = r.headers.get("location")
    if not location:
        raise HTTPException(status_code=502, detail="OAuth provider did not return an authorization URL")
    return Response(status_code=307, headers={"Location": location})


@router.get("/omnichannel/oauth/callback")
async def omnichannel_oauth_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    if not SOCIAL or not SOCIAL.startswith(("http://", "https://")):
        raise HTTPException(status_code=503, detail="Social service URL is missing or invalid for this runtime")
    params = {"code": code, "state": state, "error": error}
    params = {k: v for k, v in params.items() if v is not None}
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
            r = await client.get(f"{SOCIAL}/api/v1/omnichannel/oauth/callback", params=params)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as e:
        raise HTTPException(status_code=503, detail="OAuth callback service unavailable") from e
    if r.status_code >= 400:
        detail = r.text
        try:
            detail = r.json()
        except Exception:
            pass
        raise HTTPException(status_code=r.status_code, detail=detail)
    location = r.headers.get("location", "/connections?oauth=error&reason=callback")
    return Response(status_code=303, headers={"Location": location})


@router.get("/omnichannel/oauth/status")
async def omnichannel_oauth_status(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("GET", f"{SOCIAL}/api/v1/omnichannel/oauth/status", token)


@router.get("/omnichannel/providers")
async def omnichannel_providers(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("GET", f"{SOCIAL}/api/v1/omnichannel/providers", token)


@router.get("/omnichannel/capabilities")
async def omnichannel_capabilities(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("GET", f"{SOCIAL}/api/v1/omnichannel/capabilities", token)


@router.get("/omnichannel/connections")
async def omnichannel_connections(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("GET", f"{SOCIAL}/api/v1/omnichannel/connections", token)


@router.post("/omnichannel/connections")
async def omnichannel_add_connection(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_registration_token(creds)
    return await call("POST", f"{SOCIAL}/api/v1/omnichannel/connections", token, json=body)

@router.get("/omnichannel/connections/{connection_id}")
async def omnichannel_connection(connection_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("GET", f"{SOCIAL}/api/v1/omnichannel/connections/{connection_id}", token)


@router.patch("/omnichannel/connections/{connection_id}")
async def omnichannel_update_connection(connection_id: str, body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("PATCH", f"{SOCIAL}/api/v1/omnichannel/connections/{connection_id}", token, json=body)


@router.delete("/omnichannel/connections/{connection_id}", status_code=204)
async def omnichannel_delete_connection(connection_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    await call("DELETE", f"{SOCIAL}/api/v1/omnichannel/connections/{connection_id}", token)
    return Response(status_code=204)



@router.get("/omnichannel/clients/{client_id}/identities")
async def omnichannel_client_identities(client_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("GET", f"{SOCIAL}/api/v1/omnichannel/clients/{client_id}/identities", token)


@router.get("/omnichannel/clients/search")
async def omnichannel_search_clients(q: str = Query(min_length=2, max_length=200), creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_user_token(creds)
    return await call("GET", f"{SOCIAL}/api/v1/omnichannel/clients/search", token, params={"q": q})


@router.post("/omnichannel/actions")
async def omnichannel_action(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = await omnichannel_action_token(creds)
    return await call("POST", f"{SOCIAL}/api/v1/omnichannel/actions", token, json=body)


@router.get("/blog")
async def blog(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)): return await public_call("GET", f"{SOCIAL}/api/v1/blog", params={"limit": limit, "offset": offset})


@router.get("/blog/admin")
async def blog_admin(creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("GET", f"{SOCIAL}/api/v1/blog/admin", creds.credentials)


@router.get("/blog/{slug}")
async def blog_post(slug: str): return await public_call("GET", f"{SOCIAL}/api/v1/blog/{slug}")


@router.post("/blog")
async def blog_create(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    token = creds.credentials
    if N8N_BLOG_DRAFT_TOKEN and hmac.compare_digest(token, N8N_BLOG_DRAFT_TOKEN):
        if body.get("status", "draft") != "draft":
            raise HTTPException(status_code=403, detail="n8n automation may create drafts only")
    else:
        token = await omnichannel_user_token(creds)
    return await call("POST", f"{SOCIAL}/api/v1/blog", token, json=body)


@router.put("/blog/{post_id}")
async def blog_update(post_id: str, body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("PUT", f"{SOCIAL}/api/v1/blog/{post_id}", creds.credentials, json=body)


@router.delete("/blog/{post_id}")
async def blog_delete(post_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("DELETE", f"{SOCIAL}/api/v1/blog/{post_id}", creds.credentials)


@router.post("/webhook/moneybag/ipn")
async def moneybag_webhook(request: Request):
    if not PAYMENT or not PAYMENT.startswith(("http://", "https://")):
        raise HTTPException(status_code=503, detail="Payment service URL is missing or invalid for this runtime")
    body = await request.body()
    headers = {key: value for key, value in request.headers.items() if key.lower().startswith("x-webhook-")}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(f"{PAYMENT}/api/v1/webhooks/moneybag", content=body, headers=headers)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        raise HTTPException(status_code=503, detail="Payment webhook service unavailable") from exc
    return Response(content=response.content, status_code=response.status_code, media_type=response.headers.get("content-type", "application/json").split(";", 1)[0])


@router.get("/feed")
async def feed(creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("GET", f"{SOCIAL}/api/v1/feed/me", creds.credentials)


@router.get("/conversations")
async def conversations(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{MESSAGING}/api/v1/conversations", creds.credentials)


@router.post("/conversations")
async def create_conversation(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("POST", f"{MESSAGING}/api/v1/conversations", creds.credentials, json=body)


@router.get("/conversations/{conversation_id}")
async def conversation(conversation_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{MESSAGING}/api/v1/conversations/{conversation_id}", creds.credentials)


@router.get("/conversations/{conversation_id}/messages")
async def messages(conversation_id: str, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{MESSAGING}/api/v1/messages/c/{conversation_id}", creds.credentials, params={"limit": limit, "offset": offset})


@router.post("/conversations/{conversation_id}/messages")
async def send_message(conversation_id: str, body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("POST", f"{MESSAGING}/api/v1/messages/c/{conversation_id}", creds.credentials, json=body)


@router.post("/conversations/{conversation_id}/read")
async def read_conversation(conversation_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("POST", f"{MESSAGING}/api/v1/messages/c/{conversation_id}/read", creds.credentials)


@router.patch("/messages/{message_id}")
async def edit_message(message_id: str, body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("PATCH", f"{MESSAGING}/api/v1/messages/{message_id}", creds.credentials, json=body)


@router.delete("/messages/{message_id}")
async def delete_message(message_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("DELETE", f"{MESSAGING}/api/v1/messages/{message_id}", creds.credentials)


@router.post("/messages/{message_id}/reaction")
async def react_message(message_id: str, reaction: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("POST", f"{MESSAGING}/api/v1/messages/{message_id}/reactions", creds.credentials, params={"reaction": reaction})


@router.delete("/messages/{message_id}/reaction")
async def unreact_message(message_id: str, reaction: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("DELETE", f"{MESSAGING}/api/v1/messages/{message_id}/reactions", creds.credentials, params={"reaction": reaction})


@router.post("/calls/rooms/{room_name}")
async def start_call(room_name: str, call_type: str = "video", creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("POST", f"{MEET}/api/v1/calls/rooms/{room_name}", creds.credentials, params={"call_type": call_type})


@router.post("/calls/{call_id}/{action}")
async def call_action(call_id: str, action: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    if action not in {"accept", "reject", "end"}:
        raise HTTPException(404, "unsupported call action")
    return await call("POST", f"{MEET}/api/v1/calls/{call_id}/{action}", creds.credentials)


@router.get("/calls/{call_id}")
async def call_status(call_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{MEET}/api/v1/calls/{call_id}", creds.credentials)


@router.get("/live")
async def live_status(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{LIVE}/api/v1/streams", creds.credentials)


@router.get("/social/reactions/{post_id}")
async def post_reactions(post_id: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("GET", f"{SOCIAL}/api/v1/reactions/{post_id}", creds.credentials)


@router.put("/social/reactions/{post_id}")
async def add_post_reaction(post_id: str, reaction: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("PUT", f"{SOCIAL}/api/v1/reactions/{post_id}", creds.credentials, params={"reaction": reaction})


@router.delete("/social/reactions/{post_id}")
async def remove_post_reaction(post_id: str, reaction: str, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await call("DELETE", f"{SOCIAL}/api/v1/reactions/{post_id}", creds.credentials, params={"reaction": reaction})


@router.get("/notifications")
async def notifications(creds: HTTPAuthorizationCredentials = Depends(bearer)): return await call("GET", f"{service_url('notification')}/api/v1/notifications/me", creds.credentials)


@router.post("/billing/checkout")
async def billing_checkout(body: dict, creds: HTTPAuthorizationCredentials = Depends(bearer)):
    current_user = await user(creds)
    amount, currency = body.get("amount"), body.get("currency")
    gateway = body.get("gateway", "stripe")
    if amount is None or not currency:
        raise HTTPException(status_code=422, detail="amount and currency are required")

    reference = body.get("reference") or f"shopnoltd-checkout-{current_user.get('sub')}"
    idempotency_key = body.get("idempotency_key") or f"legacy-checkout:{reference}"
    payload = {
        "method": gateway,
        "amount": amount,
        "currency": str(currency).upper(),
        "idempotency_key": idempotency_key,
        "return_url": body.get("return_url") or "https://shopnoltd.dpdns.org/checkout/complete",
        "metadata": {
            "reference": reference,
            "customer_phone": body.get("customer_phone"),
            "customer_name": current_user.get("name") or current_user.get("preferred_username"),
            "customer_email": current_user.get("email"),
        },
    }
    return await call("POST", f"{PAYMENT}/api/v1/deposits", creds.credentials, json=payload)


@router.get("/rate/{frm}/{to}")
async def rate(frm: str, to: str, creds: HTTPAuthorizationCredentials = Depends(bearer)): return await payment_exchange_rate(frm, to, creds)
