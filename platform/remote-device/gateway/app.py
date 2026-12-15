import base64
import json
import os
import re
import shlex
from urllib.parse import parse_qs, urlencode

import httpx
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, Response
from jose import JWTError, jwt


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


async def verify_user(request: Request, bearer_token: str | None = None) -> dict:
    authorization = f"Bearer {bearer_token}" if bearer_token else request.headers.get("Authorization", "")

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
    include_authorization: bool = False,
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

    if include_authorization and request.headers.get("Authorization"):
        headers["Authorization"] = request.headers["Authorization"]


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

    if str(device.get("platform") or "").strip().lower() == "browser":
        raise HTTPException(status_code=409, detail="Browser profiles cannot use MeshCentral; browser-session integration is not implemented.")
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

    if str(device.get("platform") or "").strip().lower() == "browser":
        raise HTTPException(status_code=409, detail="Browser profiles cannot use MeshCentral; browser-session integration is not implemented.")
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

    # NEVER trust owner_id supplied by the browser.
    # Ownership is always the verified Keycloak subject.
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
    if str(device.get("platform") or "").strip().lower() == "browser":
        raise HTTPException(status_code=409, detail="Browser profiles cannot use MeshCentral; browser-session integration is not implemented.")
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


@app.post("/api/devices/{device_id}/browser-session/pairing")
async def create_browser_session_pairing(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or str(device.get("platform") or "").lower() != "browser" or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="browser profile not found")
    body = await request.body()
    if len(body) > 4096:
        raise HTTPException(status_code=413, detail="browser session options too large")
    return await registry_control_request("POST", f"/api/devices/{device_id}/browser-session/pairing", body or b"{}", parse_json=True)

@app.get("/api/devices/{device_id}/browser-session")
async def get_browser_session_status(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or str(device.get("platform") or "").lower() != "browser" or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="browser profile not found")
    return {"device_id": device_id, "status": device.get("browser_session_status", "not_paired"), "last_seen": device.get("browser_session_last_seen")}

@app.delete("/api/devices/{device_id}/browser-session")
async def revoke_browser_session(device_id: str, request: Request):
    identity = await verify_user(request)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or str(device.get("platform") or "").lower() != "browser" or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="browser profile not found")
    return await registry_control_request("DELETE", f"/api/devices/{device_id}/browser-session", parse_json=True)

@app.post("/api/browser-session/consume")
async def consume_browser_session(request: Request):
    body = await request.body()
    if len(body) > 4096:
        raise HTTPException(status_code=413, detail="browser pairing request too large")
    return await registry_request("POST", "/api/browser-session/consume", request)

@app.post("/api/browser-session/heartbeat")
async def browser_session_heartbeat(request: Request):
    return await registry_request("POST", "/api/browser-session/heartbeat", request, include_authorization=True)

@app.post("/api/devices/{device_id}/setup-download")
async def download_native_setup(device_id: str, request: Request):
    # IDs are interpolated into generated PowerShell and shell setup artifacts.
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,100}", device_id):
        raise HTTPException(status_code=400, detail="invalid device ID")
    origin = request.headers.get("Origin", "")
    if origin not in {"https://shopnoltd.dpdns.org", "https://devices.shopnoltd.dpdns.org"}:
        raise HTTPException(status_code=403, detail="same-site setup request required")
    if request.headers.get("Sec-Fetch-Site", "same-site") not in {"same-origin", "same-site"}:
        raise HTTPException(status_code=403, detail="cross-site setup request rejected")
    raw = await request.body()
    if len(raw) > 8192:
        raise HTTPException(status_code=413, detail="setup request too large")
    try:
        fields = parse_qs(raw.decode("utf-8"), strict_parsing=True)
        access_token = fields.get("access_token", [""])[0]
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(status_code=400, detail="invalid setup request")
    identity = await verify_user(request, bearer_token=access_token)
    devices = await registry_control_request("GET", "/api/devices", parse_json=True)
    device = next((item for item in devices if isinstance(item, dict) and item.get("id") == device_id), None)
    if device is None or (not identity["is_platform_admin"] and device.get("owner_id") != identity["subject"]):
        raise HTTPException(status_code=404, detail="device not found")
    if device.get("executor_enabled") is True:
        raise HTTPException(status_code=409, detail="device is already enrolled")
    platform = str(device.get("platform") or "").strip().lower()
    if platform not in {"windows", "linux"}:
        raise HTTPException(status_code=409, detail="native setup is currently supported for Windows and Linux/WSL only")
    grant = await registry_control_request(
        "POST",
        f"/api/devices/{device_id}/pairing",
        json.dumps({"platform": platform, "created_by": identity["subject"]}, separators=(",", ":")).encode(),
        parse_json=True,
    )
    secret = grant.get("pairing_secret") if isinstance(grant, dict) else None
    if not isinstance(secret, str) or not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", secret):
        # Revoke malformed grants rather than leaving an unusable live credential.
        try:
            await registry_control_request("DELETE", f"/api/devices/{device_id}/pairing")
        except Exception:
            pass
        raise HTTPException(status_code=502, detail="pairing service did not create a valid setup grant")
    try:
        gateway = "https://devices.shopnoltd.dpdns.org"
        if platform == "windows":
            setup_source = "\r\n".join([
                "$ErrorActionPreference='Stop'",
                f"$deviceId='{device_id}'",
                f"$pairingSecret='{secret}'",
                f"$gateway='{gateway}'",
                "$installerUrl='https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/e367a06e0327f806e87daecd105c41dfd7191639/platform/remote-device/executor/install-windows.ps1'",
                "$expectedHash='e673ea04257a230d88cca7a9d5653c6303c8ce8490e71d39f1b3db611f546b56'",
                "$installerPath=Join-Path $env:TEMP ('shopnoltd-installer-'+[guid]::NewGuid().ToString('N')+'.ps1')",
                "try {",
                "  Invoke-WebRequest -UseBasicParsing -Uri $installerUrl -TimeoutSec 30 -OutFile $installerPath",
                "  $actualHash=(Get-FileHash -LiteralPath $installerPath -Algorithm SHA256).Hash.ToLowerInvariant()",
                "  if ($actualHash -ne $expectedHash) { throw 'Shopnoltd installer integrity check failed.' }",
                "  & $installerPath -DeviceId $deviceId -GatewayUrl $gateway -PairingSecret $pairingSecret",
                "} finally { $pairingSecret=$null; Remove-Item -LiteralPath $installerPath -Force -ErrorAction SilentlyContinue }",
            ])
            encoded = base64.b64encode(setup_source.encode("utf-8")).decode("ascii")
            artifact = "\r\n".join([
                "@echo off", "setlocal",
                "set \"payload=%TEMP%\\Shopnoltd-Setup-%RANDOM%-%RANDOM%.b64\"",
                "set \"script=%TEMP%\\Shopnoltd-Setup-%RANDOM%-%RANDOM%.ps1\"",
                f"> \"%payload%\" echo {encoded}",
                "certutil.exe -f -decode \"%payload%\" \"%script%\" >nul",
                "del /f /q \"%payload%\" >nul 2>&1",
                "if errorlevel 1 (echo Shopnoltd setup could not be prepared.& pause& exit /b 1)",
                "powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"%script%\"",
                "del /f /q \"%script%\" >nul 2>&1", "del /f /q \"%~f0\" >nul 2>&1", "endlocal",
            ]).encode("utf-8")
            filename, media_type = "Shopnoltd-Windows-Setup.cmd", "application/octet-stream"
        else:
            secret_b64 = base64.b64encode(secret.encode()).decode("ascii")
            raw_url = "https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/e367a06e0327f806e87daecd105c41dfd7191639/platform/remote-device/executor"
            script = "\n".join([
                "#!/usr/bin/env bash", "set -euo pipefail", "umask 077",
                "tmp=\"$(mktemp -d)\"", "trap 'rm -rf \"$tmp\"; if [[ -f \"$0\" ]]; then rm -f -- \"$0\"; fi' EXIT",
                f"printf '%s' '{secret_b64}' | base64 -d > \"$tmp/pairing.secret\"",
                "chmod 600 \"$tmp/pairing.secret\"",
                f"curl -fsSL '{raw_url}/agent.py' -o \"$tmp/agent.py\"",
                f"curl -fsSL '{raw_url}/install-wsl.sh' -o \"$tmp/install-wsl.sh\"",
                f"SHOPNOLTD_PAIRING_SECRET_FILE=\"$tmp/pairing.secret\" bash \"$tmp/install-wsl.sh\" {shlex.quote(device_id)} {shlex.quote(gateway)}",
            ])
            artifact, filename, media_type = script.encode("utf-8"), "Shopnoltd-Linux-WSL-Setup.sh", "application/octet-stream"
    except Exception:
        try:
            await registry_control_request("DELETE", f"/api/devices/{device_id}/pairing")
        except Exception:
            pass
        raise
    return Response(
        content=artifact,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
            "Expires": "0",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Length": str(len(artifact)),
        },
    )


@app.post("/api/devices/{device_id}/pairing")
async def create_pairing_session(device_id: str, request: Request):
    await verify_user(request)
    raise HTTPException(status_code=410, detail="Use the secure setup download flow.")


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
# Owner-scoped live device diagnostics / automation
# ------------------------------------------------------------

READ_ONLY_DEVICE_OPERATIONS = {
    "system.info",
    "windows.info",
    "wsl.info",
    "k3s.info",
    "k8s.pods",
    "k8s.services",
    "host.diagnostics",
    "disk.status",
    "memory.status",
    "shopnoltd.health",
    "remote-device.status",
}


async def owned_executor_device(device_id: str, request: Request) -> tuple[dict, dict]:
    identity = await verify_user(request)
    devices = await registry_control_request(
        "GET",
        "/api/devices",
        parse_json=True,
    )
    device = next(
        (item for item in devices if isinstance(item, dict) and item.get("id") == device_id),
        None,
    )
    if device is None or (
        not identity["is_platform_admin"]
        and device.get("owner_id") != identity["subject"]
    ):
        raise HTTPException(status_code=404, detail="device not found")
    if not device.get("executor_enabled"):
        raise HTTPException(
            status_code=409,
            detail="device executor is not enrolled; connect the device agent first",
        )
    if str(device.get("platform") or "").strip().lower() not in {"windows", "linux", "macos"}:
        raise HTTPException(
            status_code=409,
            detail="approved live diagnostics are currently available for enrolled Windows, Linux and macOS executors",
        )
    return identity, device


@app.post("/api/devices/{device_id}/automation/jobs")
async def create_device_automation_job(device_id: str, request: Request):
    identity, device = await owned_executor_device(device_id, request)
    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid JSON body") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object required")
    operation = payload.get("operation")
    if operation not in READ_ONLY_DEVICE_OPERATIONS:
        raise HTTPException(
            status_code=400,
            detail="operation is not in the approved read-only device automation allowlist",
        )
    job = await registry_control_request(
        "POST",
        "/api/control/jobs",
        json.dumps(
            {
                "device_id": device_id,
                "operation": operation,
                "created_by": identity["subject"],
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode(),
        parse_json=True,
    )
    return job


@app.get("/api/devices/{device_id}/automation/jobs/{job_id}")
async def get_device_automation_job(device_id: str, job_id: str, request: Request):
    await owned_executor_device(device_id, request)
    job = await registry_control_request(
        "GET",
        f"/api/control/jobs/{job_id}",
        parse_json=True,
    )
    if not isinstance(job, dict) or job.get("device_id") != device_id:
        raise HTTPException(status_code=404, detail="automation job not found")
    return job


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
