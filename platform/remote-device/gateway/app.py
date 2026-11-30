import asyncio
import hashlib
import hmac
import json
import os
import secrets
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, Response
from jose import JWTError, jwt
from redis.asyncio import Redis
from redis.exceptions import RedisError


app = FastAPI(
    title="Shopnoltd Remote Device Gateway",
    version="3.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://shopnoltd.dpdns.org", "https://devices.shopnoltd.dpdns.org"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
    max_age=600,
)


MESH_URL = os.getenv(
    "MESH_URL",
    "https://remote-engine.shopnoltd.dpdns.org",
).rstrip("/")

PORTAL_URL = os.getenv(
    "PORTAL_URL",
    "https://devices.shopnoltd.dpdns.org",
).rstrip("/")


REGISTRY_URL = os.getenv(
    "REGISTRY_URL",
    "http://remote-device-registry.shopno-tools.svc.cluster.local:8080",
).rstrip("/")


KEYCLOAK_ISSUER = os.getenv(
    "KEYCLOAK_ISSUER",
    "https://auth.shopnoltd.dpdns.org/realms/shopnoltd",
).rstrip("/")


KEYCLOAK_AUDIENCE = os.getenv(
    "KEYCLOAK_AUDIENCE",
    "account",
)


REGISTRY_CONTROL_TOKEN = os.getenv(
    "REGISTRY_CONTROL_TOKEN",
)


DEVICE_SESSION_REDIS_URL = os.getenv(
    "DEVICE_SESSION_REDIS_URL",
    "redis://remote-device-session-broker.shopno-tools.svc.cluster.local:6379/0",
)
DEVICE_SESSION_REDIS_PASSWORD = os.getenv("DEVICE_SESSION_REDIS_PASSWORD")

_browser_broker: Redis | None = None
BROWSER_SESSION_TTL_SECONDS = 8 * 60 * 60
BROWSER_VIEWER_TICKET_TTL_SECONDS = 60
BROWSER_VIEWER_COMMANDS = {
    "status", "tabs.list", "screen.capture", "tab.activate",
    "tab.click", "tab.type", "tab.navigate",
}
BROWSER_AGENT_EVENTS = {
    "status.result", "tabs.result", "screen.result",
    "command.result", "error", "session.closed",
}


async def browser_broker() -> Redis:
    global _browser_broker
    if _browser_broker is None:
        _browser_broker = Redis.from_url(
            DEVICE_SESSION_REDIS_URL,
            decode_responses=True,
            password=DEVICE_SESSION_REDIS_PASSWORD or None,
            socket_connect_timeout=2,
            socket_timeout=5,
            health_check_interval=30,
        )
    try:
        await _browser_broker.ping()
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="shared browser session broker is unavailable") from exc
    return _browser_broker


@app.on_event("shutdown")
async def close_browser_broker():
    global _browser_broker
    if _browser_broker is not None:
        await _browser_broker.aclose()
        _browser_broker = None


async def load_browser_session(session_id: str, allow_revoked: bool = False) -> dict:
    broker = await browser_broker()
    try:
        raw = await broker.get(f"shopnoltd:browser-session:{session_id}")
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="browser session store is unavailable") from exc
    if not raw:
        raise HTTPException(status_code=404, detail="browser session not found or expired")
    try:
        value = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="browser session record is invalid") from exc
    if not isinstance(value, dict) or (value.get("revoked") is True and not allow_revoked):
        raise HTTPException(status_code=404, detail="browser session not found or expired")
    return value


async def relay_browser_socket(
    websocket: WebSocket,
    session_id: str,
    incoming_channel: str,
    outgoing_channel: str,
    allowed_types: set[str],
    subprotocol: str | None = None,
    actor_id: str = "unknown",
    direction: str = "unknown",
):
    broker = await browser_broker()
    pubsub = broker.pubsub()
    await pubsub.subscribe(outgoing_channel)
    await websocket.accept(subprotocol=subprotocol)

    async def send_events():
        while True:
            event = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if event and event.get("data"):
                await websocket.send_text(event["data"])
            else:
                await asyncio.sleep(0.05)

    sender = asyncio.create_task(send_events())
    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw.encode("utf-8")) > 5 * 1024 * 1024:
                await websocket.close(code=1009, reason="message too large")
                break
            try:
                payload = json.loads(raw)
            except ValueError:
                await websocket.close(code=1003, reason="JSON messages required")
                break
            if not isinstance(payload, dict) or payload.get("type") not in allowed_types:
                await websocket.close(code=1008, reason="message type is not allowed")
                break
            await broker.publish(incoming_channel, json.dumps(payload, separators=(",", ":")))
            audit_key = f"shopnoltd:browser-audit:{session_id}"
            await broker.xadd(
                audit_key,
                {
                    "actor": actor_id[:255],
                    "direction": direction,
                    "type": str(payload.get("type") or "")[:80],
                    "request_id": str(payload.get("request_id") or "")[:100],
                    "at": str(int(__import__("time").time())),
                },
                maxlen=1000,
                approximate=True,
            )
            await broker.expire(audit_key, 30 * 24 * 60 * 60)
    except WebSocketDisconnect:
        pass
    finally:
        sender.cancel()
        try:
            await sender
        except asyncio.CancelledError:
            pass
        await pubsub.unsubscribe(outgoing_channel)
        await pubsub.aclose()


_jwks_cache = None


async def _jwks():
    global _jwks_cache

    if _jwks_cache:
        return _jwks_cache

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            f"{KEYCLOAK_ISSUER}/protocol/openid-connect/certs"
        )
        response.raise_for_status()
        _jwks_cache = response.json()

    return _jwks_cache


async def verify_user(request: Request) -> dict:
    authorization = request.headers.get("Authorization", "")

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization[7:].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        header = jwt.get_unverified_header(token)
        keys = await _jwks()

        key = next(
            k for k in keys["keys"]
            if k["kid"] == header["kid"]
        )

        claims = jwt.decode(
            token,
            key,
            algorithms=[key["alg"]],
            audience=KEYCLOAK_AUDIENCE,
            issuer=KEYCLOAK_ISSUER,
            options={
                "verify_aud": True,
                "verify_iss": True,
            },
        )

        if claims.get("azp") not in ("web-portal", "shopnoltd-web"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="invalid token client",
            )

    except (
        JWTError,
        StopIteration,
        KeyError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    roles = claims.get("roles", [])

    if not isinstance(roles, list):
        roles = []

    realm_access = claims.get("realm_access", {})

    if not isinstance(realm_access, dict):
        realm_access = {}

    realm_roles = realm_access.get("roles", [])

    if not isinstance(realm_roles, list):
        realm_roles = []

    all_roles = set(roles) | set(realm_roles)

    subject = claims.get("sub")

    if not isinstance(subject, str) or not subject.strip():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="token subject unavailable",
        )

    return {
        "claims": claims,
        "subject": subject,
        "roles": all_roles,
        "is_platform_admin": "platform_admin" in all_roles,
    }


async def verify_admin(request: Request) -> dict:
    identity = await verify_user(request)

    if not identity["is_platform_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="platform_admin role required",
        )

    return identity


async def registry_request(
    method: str,
    path: str,
    request: Request,
):
    body = await request.body()

    headers = {}

    for name in (
        "X-Shopnoltd-Device",
        "X-Shopnoltd-Agent",
        "X-Shopnoltd-Timestamp",
        "X-Shopnoltd-Nonce",
        "X-Shopnoltd-Signature",
        "Content-Type",
    ):
        value = request.headers.get(name)

        if value:
            headers[name] = value

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            response = await client.request(
                method,
                f"{REGISTRY_URL}{path}",
                content=body,
                headers=headers,
            )

    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"registry unavailable: {exc}",
        ) from exc

    content_type = response.headers.get(
        "content-type",
        "application/json",
    )

    return Response(
        content=response.content,
        status_code=response.status_code,
        media_type=(
            "application/json"
            if "application/json" in content_type
            else content_type.split(";", 1)[0]
        ),
    )


async def registry_control_request(
    method: str,
    path: str,
    body: bytes = b"",
    parse_json: bool = False,
):
    if not REGISTRY_CONTROL_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="registry control authentication is not configured",
        )

    headers = {
        "Content-Type": "application/json",
        "X-Shopnoltd-Control-Token": REGISTRY_CONTROL_TOKEN,
    }

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            response = await client.request(
                method,
                f"{REGISTRY_URL}{path}",
                content=body,
                headers=headers,
            )

    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"registry unavailable: {exc}",
        ) from exc

    if parse_json:
        if response.is_error:
            try:
                error_payload = response.json()
                detail = error_payload.get("detail", error_payload) if isinstance(error_payload, dict) else error_payload
            except ValueError:
                detail = "registry request failed"
            raise HTTPException(status_code=response.status_code, detail=detail)
        try:
            return response.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=502,
                detail="registry returned invalid JSON",
            ) from exc

    content_type = response.headers.get(
        "content-type",
        "application/json",
    )

    return Response(
        content=response.content,
        status_code=response.status_code,
        media_type=(
            "application/json"
            if "application/json" in content_type
            else content_type.split(";", 1)[0]
        ),
    )


@app.get("/")
def root():
    return RedirectResponse(
        url=f"{MESH_URL}/",
        status_code=307,
    )


@app.get("/healthz")
def healthz():
    return {
        "status": "ok",
        "service": "remote-device-gateway",
        "engine": "meshcentral",
        "executor": "enabled",
        "version": "3.2.0",
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "remote-device-gateway",
        "engine": "meshcentral",
        "executor": "enabled",
        "version": "3.2.0",
    }


@app.get("/api/healthz")
def api_healthz():
    return {
        "status": "ok",
        "service": "remote-device-gateway",
        "engine": "meshcentral",
        "executor": "enabled",
        "version": "3.2.0",
    }


@app.get("/api/connect/{device_id}")
async def connect(device_id: str, request: Request):
    identity = await verify_user(request)

    devices = await registry_control_request(
        "GET",
        "/api/devices",
        parse_json=True,
    )

    device = next(
        (
            item
            for item in devices
            if isinstance(item, dict)
            and item.get("id") == device_id
        ),
        None,
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    if (
        not identity["is_platform_admin"]
        and device.get("owner_id") != identity["subject"]
        and identity["subject"] not in (device.get("shared_user_ids") or [])
    ):
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    if str(device.get("platform") or "").strip().lower() in {"android", "ios", "termux"}:
        raise HTTPException(
            status_code=409,
            detail="MeshCentral remote desktop is not supported for this mobile platform.",
        )

    node_id = device.get("meshcentral_node_id")

    if not node_id:
        raise HTTPException(
            status_code=409,
            detail="MeshCentral device is not linked",
        )

    connect_url = (
        f"{MESH_URL}/?"
        + urlencode({
            "gotonode": node_id,
            "viewmode": "11",
            "hide": "15",
        })
    )

    return {
        "device_id": device_id,
        "engine": "meshcentral",
        "connect_url": connect_url,
    }


@app.get("/connect/{device_id}")
async def browser_connect(device_id: str, request: Request):
    identity = await verify_user(request)

    devices = await registry_control_request(
        "GET",
        "/api/devices",
        parse_json=True,
    )

    device = next(
        (
            item
            for item in devices
            if isinstance(item, dict)
            and item.get("id") == device_id
        ),
        None,
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    if (
        not identity["is_platform_admin"]
        and device.get("owner_id") != identity["subject"]
        and identity["subject"] not in (device.get("shared_user_ids") or [])
    ):
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    if str(device.get("platform") or "").strip().lower() in {"android", "ios", "termux"}:
        raise HTTPException(
            status_code=409,
            detail="MeshCentral remote desktop is not supported for this mobile platform.",
        )

    node_id = device.get("meshcentral_node_id")

    if not node_id:
        raise HTTPException(
            status_code=409,
            detail="MeshCentral device is not linked",
        )

    connect_url = (
        f"{MESH_URL}/?"
        + urlencode({
            "gotonode": node_id,
            "viewmode": "11",
            "hide": "15",
        })
    )

    return RedirectResponse(
        url=connect_url,
        status_code=307,
    )


# ------------------------------------------------------------
# Device management
# ------------------------------------------------------------

@app.get("/api/devices")
async def list_devices(request: Request):
    identity = await verify_user(request)

    devices = await registry_control_request(
        "GET",
        "/api/devices",
        parse_json=True,
    )

    visible = []
    for device in devices:
        if not isinstance(device, dict):
            continue
        is_owner = device.get("owner_id") == identity["subject"]
        is_shared = identity["subject"] in (device.get("shared_user_ids") or [])
        if identity["is_platform_admin"] or is_owner or is_shared:
            item = dict(device)
            item["shared_access"] = bool(is_shared and not is_owner)
            item.pop("shared_user_ids", None)
            visible.append(item)
    return visible


@app.post("/api/devices")
async def create_device(
    request: Request,
):
    identity = await verify_user(request)

    body = await request.body()

    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=400,
            detail="invalid JSON body",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail="JSON object required",
        )

    # Ordinary users can only create devices for themselves. A platform
    # administrator may provision a device for a user by supplying that
    # user's verified Keycloak subject in owner_id.
    requested_owner = payload.get("owner_id")
    if identity["is_platform_admin"] and isinstance(requested_owner, str) and requested_owner.strip():
        if len(requested_owner.strip()) > 255:
            raise HTTPException(status_code=400, detail="owner_id is too long")
        payload["owner_id"] = requested_owner.strip()
    else:
        payload["owner_id"] = identity["subject"]

    body = json.dumps(
        payload,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()

    created = await registry_control_request(
        "POST",
        "/api/devices",
        body,
        parse_json=True,
    )
    if isinstance(created, dict):
        created.pop("enrollment_token", None)
    return created


@app.post("/api/devices/{device_id}/meshcentral-link")
async def link_meshcentral_device(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="device not found")
    if str(device.get("platform") or "").strip().lower() in {"android", "ios", "termux"}:
        raise HTTPException(status_code=409, detail="MeshCentral remote desktop is not supported for this mobile platform.")
    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid JSON body") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object required")
    node_id = payload.get("meshcentral_node_id")
    if not isinstance(node_id, str) or not node_id.strip() or len(node_id.strip()) > 500:
        raise HTTPException(status_code=400, detail="a valid MeshCentral node ID is required")
    link_payload = {"meshcentral_node_id": node_id.strip()}
    mesh_id = payload.get("meshcentral_mesh_id")
    if isinstance(mesh_id, str) and mesh_id.strip():
        if len(mesh_id.strip()) > 500:
            raise HTTPException(status_code=400, detail="MeshCentral mesh ID is too long")
        link_payload["meshcentral_mesh_id"] = mesh_id.strip()
    body = json.dumps(link_payload, separators=(",", ":"), sort_keys=True).encode()
    return await registry_control_request("POST", f"/api/devices/{device_id}/meshcentral-link", body)


@app.post("/api/devices/{device_id}/shares")
async def create_device_share(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="device not found")
    try:
        payload = json.loads((await request.body()).decode("utf-8") or "{}")
        hours = int(payload.get("expires_in_hours", 24)) if isinstance(payload, dict) else 24
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="invalid share request") from exc
    if hours < 1 or hours > 168:
        raise HTTPException(status_code=400, detail="share link expiry must be between 1 and 168 hours")
    created = await registry_control_request(
        "POST", f"/api/devices/{device_id}/shares",
        json.dumps({"created_by": identity["subject"], "expires_in_hours": hours}).encode(),
        parse_json=True,
    )
    share_url = PORTAL_URL + "/?share=" + created["token"]
    return {"device_id": device_id, "share_url": share_url, "expires_at": created["expires_at"], "single_use": True}


@app.post("/api/shares/redeem")
async def redeem_device_share(request: Request):
    identity = await verify_user(request)
    try:
        payload = json.loads((await request.body()).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="invalid JSON body") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("token"), str) or not payload["token"].strip():
        raise HTTPException(status_code=400, detail="share token required")
    device = await registry_control_request(
        "POST", "/api/shares/redeem",
        json.dumps({"token": payload["token"].strip(), "user_id": identity["subject"]}).encode(),
        parse_json=True,
    )
    if isinstance(device, dict):
        device.pop("shared_user_ids", None)
        device["shared_access"] = True
    return device


@app.delete("/api/devices/{device_id}/shares/{shared_user_id}")
async def revoke_device_share(device_id: str, shared_user_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="device not found")
    return await registry_control_request("DELETE", f"/api/devices/{device_id}/shares/{shared_user_id}")


@app.post("/api/devices/{device_id}/pairing")
async def create_pairing_session(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="device not found")
    if device.get("executor_enabled") is True:
        raise HTTPException(status_code=409, detail="device is already enrolled")
    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid JSON body") from exc
    platform = str(payload.get("platform") or device.get("platform") or "").strip().lower() if isinstance(payload, dict) else ""
    if platform not in {"windows", "linux", "macos", "android"}:
        raise HTTPException(status_code=400, detail="unsupported pairing platform")
    body = json.dumps({"platform": platform, "created_by": identity["subject"]}, separators=(",", ":"), sort_keys=True).encode()
    return await registry_control_request("POST", f"/api/devices/{device_id}/pairing", body, parse_json=True)


@app.get("/api/devices/{device_id}/pairing")
async def get_pairing_status(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="device not found")
    return await registry_control_request("GET", f"/api/devices/{device_id}/pairing", parse_json=True)


@app.delete("/api/devices/{device_id}/pairing")
async def cancel_pairing_session(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="device not found")
    return await registry_control_request("DELETE", f"/api/devices/{device_id}/pairing", parse_json=True)


@app.post("/api/pairing/consume")
async def consume_pairing_session(request: Request):
    # The one-time pairing secret is sent only by the local bootstrapper over TLS.
    # It is never returned to or stored by the browser after the pairing handoff.
    body = await request.body()
    if len(body) > 4096:
        raise HTTPException(status_code=413, detail="pairing request too large")
    return await registry_request("POST", "/api/pairing/consume", request)


@app.post("/api/devices/{device_id}/enrollment-token")
async def regenerate_enrollment_token(
    device_id: str,
    request: Request,
):
    identity = await verify_user(request)

    devices = await registry_control_request(
        "GET",
        "/api/devices",
        parse_json=True,
    )

    device = next(
        (
            item
            for item in devices
            if isinstance(item, dict)
            and item.get("id") == device_id
        ),
        None,
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    if (
        not identity["is_platform_admin"]
        and device.get("owner_id") != identity["subject"]
    ):
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    if device.get("executor_enabled") is True:
        raise HTTPException(
            status_code=409,
            detail="device is already enrolled",
        )

    return await registry_control_request(
        "POST",
        f"/api/devices/{device_id}/enrollment-token",
    )


@app.delete("/api/devices/{device_id}")
async def delete_device(
    device_id: str,
    request: Request,
):
    identity = await verify_user(request)

    devices = await registry_control_request(
        "GET",
        "/api/devices",
        parse_json=True,
    )

    device = next(
        (
            item
            for item in devices
            if isinstance(item, dict)
            and item.get("id") == device_id
        ),
        None,
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    if (
        not identity["is_platform_admin"]
        and device.get("owner_id") != identity["subject"]
    ):
        raise HTTPException(
            status_code=404,
            detail="device not found",
        )

    return await registry_control_request(
        "DELETE",
        f"/api/devices/{device_id}",
    )


# ------------------------------------------------------------
# Owner-scoped device workspace API
# ------------------------------------------------------------

DEVICE_WORKSPACE_OPERATIONS = {
    "system.info", "windows.info", "wsl.info", "k3s.info", "k8s.pods",
    "k8s.services", "git.status", "shopnoltd.health", "disk.status",
    "memory.status", "remote-device.status",
}
DEVICE_PLATFORM_OPERATIONS = {
    "windows": DEVICE_WORKSPACE_OPERATIONS,
    "linux": {"system.info", "disk.status", "memory.status", "shopnoltd.health", "remote-device.status"},
    "macos": {"system.info", "disk.status", "memory.status", "shopnoltd.health", "remote-device.status"},
    "android": {"system.info", "android.info", "android.battery", "android.network", "android.storage", "disk.status", "memory.status", "shopnoltd.health", "remote-device.status"},
    "termux": {"system.info", "disk.status", "memory.status", "shopnoltd.health", "remote-device.status"},
}


async def owned_device(device_id: str, request: Request) -> dict:
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next(
        (item for item in devices if isinstance(item, dict) and item.get("id") == device_id),
        None,
    )
    if device is None:
        raise HTTPException(status_code=404, detail="device not found")
    is_owner = device.get("owner_id") == identity["subject"]
    is_shared = identity["subject"] in (device.get("shared_user_ids") or [])
    if not identity["is_platform_admin"] and not is_owner and not is_shared:
        raise HTTPException(status_code=404, detail="device not found")
    return device


@app.post("/api/devices/{device_id}/browser-sessions")
async def create_browser_session(device_id: str, request: Request):
    device = await owned_device(device_id, request)
    platform = str(device.get("platform") or "").lower()
    if platform not in {"chrome", "edge", "brave", "opera"}:
        raise HTTPException(status_code=409, detail="remote browser sessions currently require the Shopnoltd Chromium-based browser extension")
    identity = await verify_user(request)
    if identity["subject"] != device.get("owner_id"):
        raise HTTPException(status_code=403, detail="only the device owner can pair this local browser as its agent; admins and shared users can view owner-consented sessions")
    session_id = secrets.token_urlsafe(24)
    agent_token = secrets.token_urlsafe(32)
    record = {
        "session_id": session_id,
        "device_id": device_id,
        "owner_id": device.get("owner_id"),
        "created_by": identity["subject"],
        "agent_token_hash": hashlib.sha256(agent_token.encode()).hexdigest(),
        "created_at": int(__import__("time").time()),
        "revoked": False,
    }
    broker = await browser_broker()
    try:
        await broker.set(
            f"shopnoltd:browser-session:{session_id}",
            json.dumps(record, separators=(",", ":")),
            ex=BROWSER_SESSION_TTL_SECONDS,
        )
        device_sessions_key = f"shopnoltd:browser-sessions:{device_id}"
        await broker.sadd(device_sessions_key, session_id)
        await broker.expire(device_sessions_key, BROWSER_SESSION_TTL_SECONDS)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="could not persist browser session") from exc
    try:
        await broker.xadd(
            f"shopnoltd:browser-audit:{session_id}",
            {"actor": identity["subject"], "direction": "control_plane", "type": "session.created", "request_id": "", "at": str(record["created_at"])},
            maxlen=1000,
            approximate=True,
        )
        await broker.expire(f"shopnoltd:browser-audit:{session_id}", 30 * 24 * 60 * 60)
    except RedisError as exc:
        await broker.delete(f"shopnoltd:browser-session:{session_id}")
        await broker.srem(f"shopnoltd:browser-sessions:{device_id}", session_id)
        raise HTTPException(status_code=503, detail="could not initialize browser session audit") from exc
    return {
        "session_id": session_id,
        "agent_token": agent_token,
        "agent_ws_path": f"/api/browser-agent/ws/{session_id}",
        "expires_in": BROWSER_SESSION_TTL_SECONDS,
        "consent_required": True,
    }


@app.get("/api/devices/{device_id}/browser-sessions")
async def list_browser_sessions(device_id: str, request: Request):
    await owned_device(device_id, request)
    broker = await browser_broker()
    try:
        session_ids = await broker.smembers(f"shopnoltd:browser-sessions:{device_id}")
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="browser session index is unavailable") from exc
    sessions = []
    for session_id in sorted(session_ids):
        try:
            record = await load_browser_session(session_id, allow_revoked=True)
        except HTTPException as exc:
            if exc.status_code == 404:
                await broker.srem(f"shopnoltd:browser-sessions:{device_id}", session_id)
                continue
            raise
        if record.get("device_id") == device_id:
            sessions.append({
                "session_id": session_id,
                "created_by": record.get("created_by"),
                "created_at": record.get("created_at"),
                "agent_connected": bool(record.get("agent_connected", False)),
                "revoked": bool(record.get("revoked", False)),
            })
    return sessions


@app.post("/api/devices/{device_id}/browser-sessions/{session_id}/viewer-ticket")
async def create_browser_viewer_ticket(device_id: str, session_id: str, request: Request):
    await owned_device(device_id, request)
    identity = await verify_user(request)
    record = await load_browser_session(session_id)
    if record.get("device_id") != device_id:
        raise HTTPException(status_code=404, detail="browser session not found")
    ticket = secrets.token_urlsafe(32)
    ticket_key = "shopnoltd:browser-viewer-ticket:" + hashlib.sha256(ticket.encode()).hexdigest()
    broker = await browser_broker()
    try:
        await broker.set(
            ticket_key,
            json.dumps({"session_id": session_id, "subject": identity["subject"]}, separators=(",", ":")),
            ex=BROWSER_VIEWER_TICKET_TTL_SECONDS,
        )
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="could not issue browser viewer ticket") from exc
    return {
        "ticket": ticket,
        "viewer_ws_path": f"/api/browser-viewer/ws/{session_id}",
        "expires_in": BROWSER_VIEWER_TICKET_TTL_SECONDS,
    }


@app.delete("/api/devices/{device_id}/browser-sessions/{session_id}")
async def revoke_browser_session(device_id: str, session_id: str, request: Request):
    await owned_device(device_id, request)
    record = await load_browser_session(session_id)
    if record.get("device_id") != device_id:
        raise HTTPException(status_code=404, detail="browser session not found")
    identity = await verify_user(request)
    record["revoked"] = True
    record.pop("agent_token_hash", None)
    broker = await browser_broker()
    try:
        await broker.set(
            f"shopnoltd:browser-session:{session_id}",
            json.dumps(record, separators=(",", ":")),
            ex=30 * 24 * 60 * 60,
        )
        await broker.expire(f"shopnoltd:browser-sessions:{device_id}", 30 * 24 * 60 * 60)
        await broker.xadd(
            f"shopnoltd:browser-audit:{session_id}",
            {"actor": identity["subject"], "direction": "control_plane", "type": "session.revoked", "request_id": "", "at": str(int(__import__("time").time()))},
            maxlen=1000,
            approximate=True,
        )
        await broker.expire(f"shopnoltd:browser-audit:{session_id}", 30 * 24 * 60 * 60)
        await broker.publish(f"shopnoltd:browser:{session_id}:agent", json.dumps({"type": "session.closed"}))
        await broker.publish(f"shopnoltd:browser:{session_id}:viewer", json.dumps({"type": "session.closed"}))
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="could not revoke browser session") from exc
    return {"revoked": True, "session_id": session_id}


@app.get("/api/devices/{device_id}/browser-sessions/{session_id}/audit")
async def list_browser_session_audit(device_id: str, session_id: str, request: Request):
    await owned_device(device_id, request)
    record = await load_browser_session(session_id, allow_revoked=True)
    if record.get("device_id") != device_id:
        raise HTTPException(status_code=404, detail="browser session not found")
    broker = await browser_broker()
    try:
        rows = await broker.xrevrange(f"shopnoltd:browser-audit:{session_id}", count=100)
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="browser session audit is unavailable") from exc
    return [{"id": row_id, **fields} for row_id, fields in rows]


@app.websocket("/api/browser-agent/ws/{session_id}")
async def browser_agent_socket(websocket: WebSocket, session_id: str):
    protocols = [value.strip() for value in websocket.headers.get("sec-websocket-protocol", "").split(",") if value.strip()]
    token = protocols[1] if len(protocols) == 2 and protocols[0] == "shopnoltd-device" else ""
    if not token:
        await websocket.close(code=4401, reason="device token required")
        return
    try:
        record = await load_browser_session(session_id)
        supplied_hash = hashlib.sha256(token.encode()).hexdigest()
        if not hmac.compare_digest(supplied_hash, str(record.get("agent_token_hash") or "")):
            await websocket.close(code=4403, reason="invalid device token")
            return
        broker = await browser_broker()
        record["agent_connected"] = True
        record["agent_connected_at"] = int(__import__("time").time())
        session_key = f"shopnoltd:browser-session:{session_id}"
        ttl = await broker.ttl(session_key)
        await broker.set(session_key, json.dumps(record, separators=(",", ":")), ex=max(ttl, 1))
        try:
            audit_key = f"shopnoltd:browser-audit:{session_id}"
            await broker.xadd(
                audit_key,
                {"actor": "device:" + str(record.get("device_id") or session_id), "direction": "control_plane", "type": "agent.connected", "request_id": "", "at": str(record["agent_connected_at"])},
                maxlen=1000,
                approximate=True,
            )
            await broker.expire(audit_key, 30 * 24 * 60 * 60)
            await broker.publish(f"shopnoltd:browser:{session_id}:viewer", json.dumps({"type": "agent.connected"}))
            await relay_browser_socket(
                websocket, session_id,
                f"shopnoltd:browser:{session_id}:viewer",
                f"shopnoltd:browser:{session_id}:agent",
                BROWSER_AGENT_EVENTS,
                "shopnoltd-device",
                "device:" + str(record.get("device_id") or session_id),
                "agent_to_viewer",
            )
        finally:
            raw_current = await broker.get(session_key)
            remaining = await broker.ttl(session_key)
            if raw_current and remaining > 0:
                current = json.loads(raw_current)
                if not current.get("revoked"):
                    current["agent_connected"] = False
                    await broker.set(session_key, json.dumps(current, separators=(",", ":")), ex=remaining)
                    await broker.xadd(
                        f"shopnoltd:browser-audit:{session_id}",
                        {"actor": "device:" + str(current.get("device_id") or session_id), "direction": "control_plane", "type": "agent.disconnected", "request_id": "", "at": str(int(__import__("time").time()))},
                        maxlen=1000,
                        approximate=True,
                    )
                    await broker.publish(f"shopnoltd:browser:{session_id}:viewer", json.dumps({"type": "agent.disconnected"}))
    except HTTPException:
        await websocket.close(code=4404, reason="session unavailable")
    except RedisError:
        await websocket.close(code=1013, reason="session broker unavailable")


@app.websocket("/api/browser-viewer/ws/{session_id}")
async def browser_viewer_socket(websocket: WebSocket, session_id: str):
    origin = websocket.headers.get("origin", "")
    if origin not in {"https://shopnoltd.dpdns.org", "https://devices.shopnoltd.dpdns.org"}:
        await websocket.close(code=4403, reason="untrusted viewer origin")
        return
    protocols = [value.strip() for value in websocket.headers.get("sec-websocket-protocol", "").split(",") if value.strip()]
    ticket = protocols[1] if len(protocols) == 2 and protocols[0] == "shopnoltd-viewer" else ""
    if not ticket:
        await websocket.close(code=4401, reason="viewer ticket required")
        return
    try:
        broker = await browser_broker()
        ticket_key = "shopnoltd:browser-viewer-ticket:" + hashlib.sha256(ticket.encode()).hexdigest()
        raw = await broker.getdel(ticket_key)
        if not raw:
            await websocket.close(code=4403, reason="viewer ticket expired or already used")
            return
        ticket_data = json.loads(raw)
        if ticket_data.get("session_id") != session_id:
            await websocket.close(code=4403, reason="viewer ticket does not match session")
            return
        record = await load_browser_session(session_id)
        if record.get("revoked") is True:
            await websocket.close(code=4404, reason="session revoked")
            return
        await relay_browser_socket(
            websocket, session_id,
            f"shopnoltd:browser:{session_id}:agent",
            f"shopnoltd:browser:{session_id}:viewer",
            BROWSER_VIEWER_COMMANDS,
            "shopnoltd-viewer",
            str(ticket_data.get("subject") or "unknown"),
            "viewer_to_agent",
        )
    except (HTTPException, RedisError, ValueError):
        await websocket.close(code=1013, reason="session broker unavailable")


@app.get("/api/devices/{device_id}/workspace")
async def device_workspace(device_id: str, request: Request):
    device = await owned_device(device_id, request)
    platform = str(device.get("platform") or "other").lower()
    online = device.get("status") == "online" and device.get("executor_enabled") is True
    desktop = platform in {"windows", "linux", "macos"}
    mobile = platform in {"android", "ios", "termux"}
    tv = platform in {"android_tv", "tizen_tv", "webos_tv", "roku_tv"}
    operation_sets = {
        name: sorted(operations)
        for name, operations in DEVICE_PLATFORM_OPERATIONS.items()
    }
    capabilities = {
        "inventory": True,
        "diagnostics": online and platform in operation_sets,
        "named_jobs": online and platform in operation_sets,
        "screen_view": bool(desktop and device.get("meshcentral_node_id")),
        "remote_input": bool(desktop and device.get("meshcentral_node_id")),
        "interactive_terminal": False,
        "file_manager": False,
        "browser_tabs": False,
        "reason": None,
    }
    if platform in {"browser", "chrome", "edge", "brave", "opera", "firefox", "safari"}:
        if platform in {"chrome", "edge", "brave", "opera"}:
            capabilities["reason"] = "Install the Shopnoltd Manifest V3 extension in this Chromium-based browser and explicitly enable it locally. Browser control remains limited to granted origins."
        else:
            capabilities["reason"] = "Browser profile is registered for inventory. A supported remote-control adapter is not available for this browser yet."
    elif not online:
        capabilities["reason"] = "Device executor is not enrolled and online."
    elif platform == "android":
        capabilities["reason"] = ("Android ADB bridge is enrolled and online. Read-only device diagnostics are available; screen streaming and remote input still require a separate consent-gated adapter." if online else "Android requires the Shopnoltd ADB bridge on a trusted paired host. Screen streaming and remote input are not enabled.")
    elif platform == "ios":
        capabilities["reason"] = "iOS does not expose general-purpose unattended screen, shell or filesystem control."
    elif tv:
        capabilities["reason"] = "This TV profile has no vendor-specific control adapter enrolled."
    elif platform == "render_service":
        capabilities["reason"] = "Cloud services are controlled through provider APIs, not a remote desktop agent."
    elif platform == "other":
        capabilities["reason"] = "No platform adapter is registered for this device type."
    elif desktop and not device.get("meshcentral_node_id"):
        capabilities["reason"] = "Link a MeshCentral agent to enable desktop screen control."
    return {
        "device_id": device_id,
        "name": device.get("name"),
        "platform": platform,
        "status": device.get("status"),
        "executor_enabled": bool(device.get("executor_enabled")),
        "agent_version": device.get("agent_version"),
        "hostname": device.get("hostname"),
        "capabilities": capabilities,
        "available_operations": operation_sets.get(platform, []) if online else [],
    }


@app.post("/api/devices/{device_id}/jobs")
async def create_device_workspace_job(device_id: str, request: Request):
    device = await owned_device(device_id, request)
    if device.get("executor_enabled") is not True or device.get("status") != "online":
        raise HTTPException(status_code=409, detail="device executor is offline")
    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid JSON body") from exc
    operation = payload.get("operation") if isinstance(payload, dict) else None
    platform = str(device.get("platform") or "").lower()
    if operation not in DEVICE_PLATFORM_OPERATIONS.get(platform, set()):
        raise HTTPException(status_code=400, detail="operation is not supported by this device platform")
    identity = await verify_user(request)
    body = json.dumps({
        "device_id": device_id,
        "operation": operation,
        "created_by": identity["subject"],
    }, separators=(",", ":"), sort_keys=True).encode()
    return await registry_control_request("POST", "/api/control/jobs", body, parse_json=True)


@app.get("/api/devices/{device_id}/jobs/{job_id}")
async def get_device_workspace_job(device_id: str, job_id: str, request: Request):
    await owned_device(device_id, request)
    job = await registry_control_request("GET", f"/api/control/jobs/{job_id}", parse_json=True)
    if not isinstance(job, dict) or job.get("device_id") != device_id:
        raise HTTPException(status_code=404, detail="job not found")
    return job


# ------------------------------------------------------------
# Executor API
# ------------------------------------------------------------

@app.post("/api/executor/enroll/{device_id}")
async def executor_enroll(
    device_id: str,
    request: Request,
):
    response = await registry_request(
        "POST",
        f"/api/devices/{device_id}/executor-enroll",
        request,
    )

    return response


@app.post("/api/executor/heartbeat/{device_id}")
async def executor_heartbeat(
    device_id: str,
    request: Request,
):
    response = await registry_request(
        "POST",
        f"/api/executor/heartbeat/{device_id}",
        request,
    )

    return response


@app.get("/api/executor/jobs/{device_id}")
async def executor_jobs(
    device_id: str,
    request: Request,
):
    response = await registry_request(
        "GET",
        f"/api/executor/jobs/{device_id}",
        request,
    )

    return response


@app.post("/api/executor/jobs/{job_id}/result")
async def executor_job_result(
    job_id: str,
    request: Request,
):
    response = await registry_request(
        "POST",
        f"/api/executor/jobs/{job_id}/result",
        request,
    )

    return response


# ------------------------------------------------------------
# Admin control plane
# ------------------------------------------------------------

@app.post("/api/control/jobs")
async def create_control_job(
    request: Request,
):
    claims = await verify_admin(request)

    body = await request.body()

    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=400,
            detail="invalid JSON body",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail="JSON object required",
        )

    # Do not trust client-supplied identity.
    payload["created_by"] = (
        claims.get("preferred_username")
        or claims.get("email")
        or claims.get("sub")
        or "unknown-admin"
    )

    body = json.dumps(
        payload,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()

    response = await registry_control_request(
        "POST",
        "/api/control/jobs",
        body,
    )

    return response


@app.get("/api/control/jobs/{job_id}")
async def get_control_job(
    job_id: str,
    request: Request,
):
    await verify_admin(request)

    response = await registry_control_request(
        "GET",
        f"/api/control/jobs/{job_id}",
    )

    return response
