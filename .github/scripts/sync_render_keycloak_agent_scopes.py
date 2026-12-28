#!/usr/bin/env python3
"""Reconcile consent-gated Agent scopes and retire temporary Keycloak recovery admins."""
from __future__ import annotations
import json, os, sys, urllib.error, urllib.parse, urllib.request

RENDER_SERVICE_ID = "srv-dcj2kcjtqb8s73b3iui0"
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

PERMANENT_ADMIN_USERNAME = "shopnoltd-keycloak-sync"
TEMPORARY_ADMIN_USERNAME = "shopnoltd-admin"
ADMIN_CLIENT_ID = "shopnoltd-realm"
ADMIN_CLIENT_ROLES = ("manage-clients", "view-clients", "manage-users", "view-users", "view-realm")

def find_user(token, root, username):
    query = urllib.parse.urlencode({"username": username, "exact": "true"})
    status, users = api(token, "GET", f"{root}/users?{query}")
    if status != 200 or not isinstance(users, list):
        raise RuntimeError(f"Could not look up Keycloak admin user {username}")
    return next((user for user in users if user.get("username") == username), None)

def ensure_permanent_sync_admin(token, password):
    root = "/admin/realms/master"
    user = find_user(token, root, PERMANENT_ADMIN_USERNAME)
    if not user:
        status, _ = api(token, "POST", f"{root}/users", {
            "username": PERMANENT_ADMIN_USERNAME,
            "enabled": True,
            "emailVerified": True,
            "firstName": "Shopnoltd",
            "lastName": "Keycloak Sync",
        })
        if status != 201:
            raise RuntimeError("Could not create the permanent Keycloak sync admin")
        user = find_user(token, root, PERMANENT_ADMIN_USERNAME)
    if not user or not user.get("id"):
        raise RuntimeError("Permanent Keycloak sync admin was not persisted")
    user_id = user["id"]
    user["enabled"] = True
    status, _ = api(token, "PUT", f"{root}/users/{user_id}", user)
    if status not in (200, 204):
        raise RuntimeError("Could not enable the permanent Keycloak sync admin")
    status, _ = api(token, "PUT", f"{root}/users/{user_id}/reset-password", {
        "type": "password",
        "value": password,
        "temporary": False,
    })
    if status not in (200, 204):
        raise RuntimeError("Could not set the permanent Keycloak sync admin password")

    query = urllib.parse.urlencode({"clientId": ADMIN_CLIENT_ID})
    status, clients = api(token, "GET", f"{root}/clients?{query}")
    if status != 200 or not isinstance(clients, list) or not clients or not clients[0].get("id"):
        raise RuntimeError("Keycloak realm-management client was not found")
    client_uuid = clients[0]["id"]
    status, existing = api(token, "GET", f"{root}/users/{user_id}/role-mappings/clients/{client_uuid}")
    if status != 200 or not isinstance(existing, list):
        raise RuntimeError("Could not inspect permanent sync-admin roles")
    existing_names = {role.get("name") for role in existing}
    missing = []
    for role_name in ADMIN_CLIENT_ROLES:
        status, role = api(token, "GET", f"{root}/clients/{client_uuid}/roles/{urllib.parse.quote(role_name, safe='')}")
        if status != 200 or not isinstance(role, dict) or not role.get("id"):
            raise RuntimeError(f"Required Keycloak role {role_name} was not found")
        if role_name not in existing_names:
            missing.append(role)
    if missing:
        status, _ = api(token, "POST", f"{root}/users/{user_id}/role-mappings/clients/{client_uuid}", missing)
        if status not in (200, 204):
            raise RuntimeError("Could not grant least-privilege Keycloak sync roles")
    excess = [role for role in existing if role.get("name") == "query-users"]
    if excess:
        status, _ = api(token, "DELETE", f"{root}/users/{user_id}/role-mappings/clients/{client_uuid}", excess)
        if status not in (200, 204):
            raise RuntimeError("Could not remove unnecessary Keycloak user-query permission")
    print("[OK] Permanent Shopnoltd Keycloak sync admin is provisioned with realm-scoped client/user management roles")

def remove_temporary_admin(token, active_username):
    # The temporary bootstrap admin has master-realm rights and can safely
    # remove itself as the final API operation during the one-time handoff.
    # The permanent identity is scoped to the Shopnoltd realm and never needs
    # master-realm user-list permissions on subsequent workflow runs.
    if active_username != TEMPORARY_ADMIN_USERNAME:
        print("[OK] Permanent realm-scoped sync identity active; no master-realm recovery account lookup needed")
        return
    root = "/admin/realms/master"
    temporary = find_user(token, root, TEMPORARY_ADMIN_USERNAME)
    if not temporary or not temporary.get("id"):
        print("[OK] Temporary Keycloak recovery admin is already absent")
        return
    status, _ = api(token, "DELETE", f"{root}/users/{temporary['id']}")
    if status not in (200, 204):
        raise RuntimeError("Could not remove the temporary Keycloak recovery admin")
    print("[OK] Temporary Keycloak recovery admin removed")

def main():
    env = render_environment()
    features = env.get("KC_FEATURES", "")
    if "parameterized-scopes" in features or "dynamic-scopes" in features:
        raise RuntimeError("Render Keycloak enables parameterized scopes; refusing an incompatible named-scope update")
    token = admin_token(env)
    active_username = env["KC_BOOTSTRAP_ADMIN_USERNAME"]
    if active_username == TEMPORARY_ADMIN_USERNAME:
        ensure_permanent_sync_admin(token, env["KC_BOOTSTRAP_ADMIN_PASSWORD"])
    elif active_username == PERMANENT_ADMIN_USERNAME:
        print("[OK] Using the established permanent Shopnoltd realm-scoped sync identity")
    else:
        raise RuntimeError("Render Keycloak sync username is neither the temporary recovery admin nor the permanent sync identity")
    reconcile(token)
    remove_temporary_admin(token, active_username)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"::error::{exc}")
        sys.exit(1)
