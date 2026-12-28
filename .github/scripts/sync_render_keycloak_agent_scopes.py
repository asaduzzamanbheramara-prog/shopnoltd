#!/usr/bin/env python3
"""Reconcile consent-gated optional Shopno Agent scopes on Render's public Keycloak."""
from __future__ import annotations
import json, os, sys, urllib.error, urllib.parse, urllib.request

RENDER_SERVICE_ID = "srv-dcj2kcjtqb8s73b3iui0"
# Use Render's origin hostname for server-to-server Admin REST calls.
# The public custom hostname remains the issuer and browser-facing URL.
# Bypass the Cloudflare proxy for bootstrap-admin token posts.
KEYCLOAK_BASE = "https://shopnoltd-keycloak-cloud.onrender.com"
REALM = "shopnoltd"
CLIENT_ID = "shopnoltd-web"
AUDIENCE_MAPPER = "shopno-agent-mcp-audience"
LEGACY_MAPPER_NAMES = {AUDIENCE_MAPPER, "shopno-agent-mcp-audience-repaired"}
SCOPES = {
    "shopno-agent:read": {
        "description": "Optional read-only access to the signed-in user's approved Shopno Agent browser tab.",
        "consent": "Shopno Agent read access: view the browser tab you explicitly attach and approve.",
    },
    "shopno-agent:write": {
        "description": "Optional browser interaction access for the signed-in user's approved Shopno Agent tab.",
        "consent": "Shopno Agent write access: navigate, click, type, and interact with the browser tab you explicitly approve.",
    },
}

def safe_request(url, method="GET", headers=None, body=None, form=None):
    request_headers = {"Accept": "application/json"}
    request_headers.update(headers or {})
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        request_headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        request_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{method} {urllib.parse.urlsplit(url).path} returned HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"{method} {urllib.parse.urlsplit(url).path} failed ({type(exc).__name__})") from None

def render_environment():
    token = os.environ.get("RENDER_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError("GitHub Actions secret RENDER_API_TOKEN is missing")
    print(f"::add-mask::{token}")
    url = f"https://api.render.com/v1/services/{RENDER_SERVICE_ID}/env-vars?limit=100"
    _, rows = safe_request(url, headers={"Authorization": f"Bearer {token}"})
    if not isinstance(rows, list):
        raise RuntimeError("Render environment-variable API returned an unexpected response")
    values = {}
    for row in rows:
        item = row.get("envVar") if isinstance(row, dict) else None
        if isinstance(item, dict) and isinstance(item.get("key"), str):
            values[item["key"]] = str(item.get("value") or "")
    for key in ("KC_BOOTSTRAP_ADMIN_USERNAME", "KC_BOOTSTRAP_ADMIN_PASSWORD"):
        if not values.get(key):
            raise RuntimeError(f"Render Keycloak service is missing required environment variable {key}")
    print(f"::add-mask::{values['KC_BOOTSTRAP_ADMIN_PASSWORD']}")
    return values

def admin_token(env):
    _, payload = safe_request(
        f"{KEYCLOAK_BASE}/realms/master/protocol/openid-connect/token",
        method="POST",
        form={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": env["KC_BOOTSTRAP_ADMIN_USERNAME"],
            "password": env["KC_BOOTSTRAP_ADMIN_PASSWORD"],
        },
    )
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise RuntimeError("Render Keycloak admin authentication returned no access token")
    token = payload["access_token"]
    print(f"::add-mask::{token}")
    return token

def api(token, method, path, body=None):
    return safe_request(
        f"{KEYCLOAK_BASE}{path}",
        method=method,
        headers={"Authorization": f"Bearer {token}"},
        body=body,
    )

def reconcile(token):
    root = f"/admin/realms/{urllib.parse.quote(REALM, safe='')}"
    query = urllib.parse.urlencode({"clientId": CLIENT_ID})
    status, clients = api(token, "GET", f"{root}/clients?{query}")
    if status != 200 or not isinstance(clients, list) or not clients:
        raise RuntimeError(f"Public Render Keycloak client {CLIENT_ID} was not found")
    client = clients[0]
    client_uuid = client.get("id")
    if not client_uuid:
        raise RuntimeError("Keycloak client record has no ID")

    if not client.get("consentRequired"):
        client["consentRequired"] = True
        status, _ = api(token, "PUT", f"{root}/clients/{client_uuid}", client)
        if status not in (200, 204):
            raise RuntimeError("Could not enable explicit OAuth consent for shopnoltd-web")

    status, all_scopes = api(token, "GET", f"{root}/client-scopes")
    if status != 200 or not isinstance(all_scopes, list):
        raise RuntimeError("Could not list public Keycloak client scopes")

    for name, settings in SCOPES.items():
        scope = next((item for item in all_scopes if item.get("name") == name), None)
        attributes = dict((scope or {}).get("attributes") or {})
        attributes.update({
            "include.in.token.scope": "true",
            "display.on.consent.screen": "true",
            "consent.screen.text": settings["consent"],
        })
        scope_payload = {
            "name": name,
            "description": settings["description"],
            "protocol": "openid-connect",
            "attributes": attributes,
        }
        if scope and scope.get("id"):
            scope_uuid = scope["id"]
            merged = dict(scope)
            merged.update(scope_payload)
            status, _ = api(token, "PUT", f"{root}/client-scopes/{scope_uuid}", merged)
            if status not in (200, 204):
                raise RuntimeError(f"Could not update optional scope {name}")
        else:
            status, _ = api(token, "POST", f"{root}/client-scopes", scope_payload)
            if status != 201:
                raise RuntimeError(f"Could not create optional scope {name}")
            status, refreshed = api(token, "GET", f"{root}/client-scopes")
            if status != 200 or not isinstance(refreshed, list):
                raise RuntimeError(f"Could not verify newly created scope {name}")
            scope = next((item for item in refreshed if item.get("name") == name), None)
            if not scope or not scope.get("id"):
                raise RuntimeError(f"New scope {name} was not persisted")
            scope_uuid = scope["id"]
            all_scopes = refreshed

        status, mappers = api(token, "GET", f"{root}/client-scopes/{scope_uuid}/protocol-mappers/models")
        if status != 200 or not isinstance(mappers, list):
            raise RuntimeError(f"Could not inspect protocol mappers for {name}")
        mapper = next((item for item in mappers if item.get("name") == AUDIENCE_MAPPER and item.get("protocolMapper") == "oidc-audience-mapper"), None)
        mapper_payload = {
            "name": AUDIENCE_MAPPER,
            "protocol": "openid-connect",
            "protocolMapper": "oidc-audience-mapper",
            "config": {
                "included.custom.audience": "shopno-agent-mcp",
                "included.client.audience": "",
                "id.token.claim": "false",
                "access.token.claim": "true",
                "access.tokenResponse.claim": "false",
            },
        }
        if mapper and mapper.get("id"):
            mapper_payload["id"] = mapper["id"]
            status, _ = api(token, "PUT", f"{root}/client-scopes/{scope_uuid}/protocol-mappers/models/{mapper['id']}", mapper_payload)
            if status not in (200, 204):
                raise RuntimeError(f"Could not update MCP audience mapper for {name}")
        else:
            status, _ = api(token, "POST", f"{root}/client-scopes/{scope_uuid}/protocol-mappers/models", mapper_payload)
            if status != 201:
                raise RuntimeError(f"Could not create MCP audience mapper for {name}")

        status, optional = api(token, "GET", f"{root}/clients/{client_uuid}/optional-client-scopes")
        if status != 200 or not isinstance(optional, list):
            raise RuntimeError("Could not inspect optional client-scope assignments")
        if not any(item.get("id") == scope_uuid for item in optional):
            status, _ = api(token, "PUT", f"{root}/clients/{client_uuid}/optional-client-scopes/{scope_uuid}")
            if status not in (200, 204):
                raise RuntimeError(f"Could not attach optional scope {name}")

    status, mappers = api(token, "GET", f"{root}/clients/{client_uuid}/protocol-mappers/models")
    if status != 200 or not isinstance(mappers, list):
        raise RuntimeError("Could not inspect client-level protocol mappers")
    for mapper in mappers:
        if mapper.get("name") in LEGACY_MAPPER_NAMES and mapper.get("protocolMapper") == "oidc-audience-mapper" and mapper.get("id"):
            status, _ = api(token, "DELETE", f"{root}/clients/{client_uuid}/protocol-mappers/models/{mapper['id']}")
            if status not in (200, 204):
                raise RuntimeError("Could not remove legacy client-level MCP audience mapper")

    status, verified_client = api(token, "GET", f"{root}/clients/{client_uuid}")
    if status != 200 or not verified_client.get("consentRequired"):
        raise RuntimeError("OAuth consent requirement did not persist")
    status, optional = api(token, "GET", f"{root}/clients/{client_uuid}/optional-client-scopes")
    if status != 200 or not isinstance(optional, list):
        raise RuntimeError("Could not verify optional scopes")
    optional_names = {item.get("name") for item in optional}
    if set(SCOPES) - optional_names:
        raise RuntimeError(f"Optional scope assignment missing: {sorted(set(SCOPES) - optional_names)}")
    status, defaults = api(token, "GET", f"{root}/clients/{client_uuid}/default-client-scopes")
    if status != 200 or not isinstance(defaults, list):
        raise RuntimeError("Could not verify default scope assignments")
    if set(SCOPES) & {item.get("name") for item in defaults}:
        raise RuntimeError("An Agent scope was incorrectly assigned as a default scope")
    status, mappers = api(token, "GET", f"{root}/clients/{client_uuid}/protocol-mappers/models")
    if status != 200 or any(item.get("name") in LEGACY_MAPPER_NAMES for item in mappers or []):
        raise RuntimeError("Legacy client-level MCP audience mapper remains present")
    print("[OK] Public Render Keycloak: shopnoltd-web requires OAuth consent")
    print("[OK] shopno-agent:read and shopno-agent:write are optional, not default scopes")
    print("[OK] shopno-agent-mcp audience is scoped to the optional Agent scopes only")

def main():
    env = render_environment()
    features = env.get("KC_FEATURES", "")
    if "parameterized-scopes" in features or "dynamic-scopes" in features:
        raise RuntimeError("Render Keycloak enables parameterized scopes; refusing an incompatible named-scope update")
    reconcile(admin_token(env))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"::error::{exc}")
        sys.exit(1)
