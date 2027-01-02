#!/usr/bin/env python3
# Runtime OIDC client reconciliation is performed by the dedicated Keycloak sync workflow.

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

KEYCLOAK_URL = os.environ.get("KEYCLOAK_URL", "http://keycloak.shopno-identity.svc.cluster.local").rstrip("/")
KEYCLOAK_HEALTH_URL = os.environ.get("KEYCLOAK_HEALTH_URL", "http://keycloak.shopno-identity.svc.cluster.local:9000/health/ready").strip()
REALM = os.environ.get("KEYCLOAK_REALM", "shopnoltd")
ADMIN_USER = os.environ.get("KEYCLOAK_ADMIN_USER", "shopnoltd-admin")
ADMIN_PASSWORD = os.environ.get("KEYCLOAK_ADMIN_PASSWORD")

CLIENT_IDS = ["shopnoltd-web", "web-portal"]

REQUIRED_REDIRECT_URIS = [
    "https://mail-api.shopnoltd.dpdns.org/docs/oauth2-redirect",
    "http://localhost:5173/callback",
    "https://shopnoltd.dpdns.org/callback",
    "https://www.shopnoltd.dpdns.org/callback",
    "https://www.shopnoltd.dpdns.org/*",
    "https://feat-shopno-agent-install-fl.shopnoltd-web-portal.pages.dev/callback",
    "https://5327e148.shopnoltd-web-portal.pages.dev/callback",
    "https://fix-connections-overview-res.shopnoltd-web-portal.pages.dev/callback",
    "https://fix-cloudflare-pages-preview.shopnoltd-web-portal.pages.dev/callback",
    "https://42edaa09.shopnoltd-web-portal.pages.dev/callback",
    "https://cloudflare-pages-preview-202.shopnoltd-web-portal.pages.dev/callback",
    "https://web-portal.shopnoltd.dpdns.org/callback",
    "https://files.shopnoltd.dpdns.org/callback",
    "https://shopnoltd.dpdns.org/android-cloud/callback",
    "https://admin-portal.shopnoltd.dpdns.org/callback",
    "https://devices.shopnoltd.dpdns.org/",
    "https://devices.shopnoltd.dpdns.org/callback",
    "https://sessions.shopnoltd.dpdns.org/*",
    "https://sessions.shopnoltd.dpdns.org/callback",
    "https://device.shopnoltd.dpdns.org/",
    "https://device.shopnoltd.dpdns.org/callback",
    "https://android.shopnoltd.dpdns.org/",
    "https://android.shopnoltd.dpdns.org/callback",
    "shopnoltdcollect://oauth/callback",
]

REQUIRED_WEB_ORIGINS = [
    "https://mail-api.shopnoltd.dpdns.org",
    "http://localhost:5173",
    "https://shopnoltd.dpdns.org",
    "https://www.shopnoltd.dpdns.org",
    "https://feat-shopno-agent-install-fl.shopnoltd-web-portal.pages.dev",
    "https://5327e148.shopnoltd-web-portal.pages.dev",
    "https://fix-connections-overview-res.shopnoltd-web-portal.pages.dev",
    "https://fix-cloudflare-pages-preview.shopnoltd-web-portal.pages.dev",
    "https://42edaa09.shopnoltd-web-portal.pages.dev",
    "https://cloudflare-pages-preview-202.shopnoltd-web-portal.pages.dev",
    "https://web-portal.shopnoltd.dpdns.org",
    "https://files.shopnoltd.dpdns.org",
    "https://admin-portal.shopnoltd.dpdns.org",
    "https://devices.shopnoltd.dpdns.org",
    "https://sessions.shopnoltd.dpdns.org",
    "https://device.shopnoltd.dpdns.org",
    "https://android.shopnoltd.dpdns.org",
]

WEB_PORTAL_REDIRECT_URIS = [
    "https://shopnoltd.dpdns.org/*",
    "https://shopnoltd.dpdns.org/callback",
    "https://www.shopnoltd.dpdns.org/*",
    "https://www.shopnoltd.dpdns.org/callback",
    "https://fix-cloudflare-pages-preview.shopnoltd-web-portal.pages.dev/callback",
    "https://5327e148.shopnoltd-web-portal.pages.dev/callback",
    "https://fix-connections-overview-res.shopnoltd-web-portal.pages.dev/callback",
    "https://web-portal.shopnoltd.dpdns.org/*",
    "https://web-portal.shopnoltd.dpdns.org/callback",
    "https://billing.shopnoltd.dpdns.org/*",
    "https://billing.shopnoltd.dpdns.org/callback",
    "https://payment.shopnoltd.dpdns.org/*",
    "https://payment.shopnoltd.dpdns.org/callback",
    "https://exchange.shopnoltd.dpdns.org/*",
    "https://exchange.shopnoltd.dpdns.org/callback",
    "https://admin.shopnoltd.dpdns.org/*",
    "https://admin.shopnoltd.dpdns.org/callback",
    "https://support.shopnoltd.dpdns.org/*",
    "https://support.shopnoltd.dpdns.org/callback",
]

WEB_PORTAL_WEB_ORIGINS = [
    "https://shopnoltd.dpdns.org",
    "https://www.shopnoltd.dpdns.org",
    "https://fix-cloudflare-pages-preview.shopnoltd-web-portal.pages.dev",
    "https://5327e148.shopnoltd-web-portal.pages.dev",
    "https://fix-connections-overview-res.shopnoltd-web-portal.pages.dev",
    "https://web-portal.shopnoltd.dpdns.org",
    "https://billing.shopnoltd.dpdns.org",
    "https://payment.shopnoltd.dpdns.org",
    "https://exchange.shopnoltd.dpdns.org",
    "https://admin.shopnoltd.dpdns.org",
    "https://support.shopnoltd.dpdns.org",
]

CLIENT_CONFIG = {
    "shopnoltd-web": {"redirect_uris": REQUIRED_REDIRECT_URIS, "web_origins": REQUIRED_WEB_ORIGINS},
    "web-portal": {"redirect_uris": WEB_PORTAL_REDIRECT_URIS, "web_origins": WEB_PORTAL_WEB_ORIGINS},
}
POST_LOGOUT_REDIRECT_URIS = {
    "shopnoltd-web": "https://shopnoltd.dpdns.org/*",
    "web-portal": "https://web-portal.shopnoltd.dpdns.org/*",
}

DEVICE_AUTHORIZATION_GRANT_ATTRIBUTE = "oauth2.device.authorization.grant.enabled"


def device_authorization_attributes(attributes, client_id):
    """Keycloak stores the device grant switch in client attributes, not a top-level field."""
    result = dict(attributes or {})
    result[DEVICE_AUTHORIZATION_GRANT_ATTRIBUTE] = "true" if client_id == "shopnoltd-web" else "false"
    return result


API_AUDIENCE_MAPPER_NAME = "api-service-audience"
API_AUDIENCE_REPAIR_MAPPER_NAME = "api-service-audience-repaired"
AI_AUDIENCE_MAPPER_NAME = "ai-platform-audience"
AI_AUDIENCE_REPAIR_MAPPER_NAME = "ai-platform-audience-repaired"
STORAGE_AUDIENCE_MAPPER_NAME = "storage-service-audience"
STORAGE_AUDIENCE_REPAIR_MAPPER_NAME = "storage-service-audience-repaired"
MAIL_AUDIENCE_MAPPER_NAME = "mail-service-audience"
MAIL_AUDIENCE_REPAIR_MAPPER_NAME = "mail-service-audience-repaired"
MCP_AUDIENCE_MAPPER_NAME = "shopno-agent-mcp-audience"
MCP_AUDIENCE_REPAIR_MAPPER_NAME = "shopno-agent-mcp-audience-repaired"


SOCIAL_PROVIDERS = {
    "google": {
        "providerId": "google",
        "clientIdEnv": "GOOGLE_CLIENT_ID",
        "clientSecretEnv": "GOOGLE_CLIENT_SECRET",
        "scope": "openid profile email",
    },
    "facebook": {
        "providerId": "facebook",
        "clientIdEnv": "FACEBOOK_LOGIN_APP_ID",
        "clientSecretEnv": "FACEBOOK_LOGIN_APP_SECRET",
        "scope": "email public_profile",
        # Meta's Facebook profile response exposes an email field but does not
        # provide a standard email_verified claim for Keycloak to validate.
        "trustEmail": False,
    },
    "github": {
        "providerId": "github",
        "clientIdEnv": "GITHUB_CLIENT_ID",
        "clientSecretEnv": "GITHUB_CLIENT_SECRET",
        "scope": "user:email read:user",
        # The Keycloak GitHub provider imports the primary email but not its
        # verified flag, so require Shopnoltd-side verification.
        "trustEmail": False,
    },
}


def request(method, path, token=None, body=None, form=False):
    data = None
    if body is not None:
        data = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
    req = urllib.request.Request(f"{KEYCLOAK_URL}{path}", data=data, method=method)
    req.add_header("Content-Type", "application/x-www-form-urlencoded" if form else "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        print(f"[WARN] Keycloak request {method} {path} failed: {type(reason).__name__}: {reason}", file=sys.stderr, flush=True)
        return None, None


def wait_for_keycloak_ready(retry_attempts=60, poll_seconds=3):
    """Wait for the configured public or internal Keycloak readiness URL before admin API calls."""
    if retry_attempts < 1:
        raise ValueError("retry_attempts must be at least 1")
    last_error = "no response"
    for attempt in range(1, retry_attempts + 1):
        try:
            with urllib.request.urlopen(KEYCLOAK_HEALTH_URL, timeout=5) as response:
                if response.status == 200:
                    print("[OK] Keycloak readiness endpoint is healthy", flush=True)
                    return
                last_error = f"HTTP {response.status}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            last_error = f"{type(reason).__name__}: {reason}"
        if attempt == 1 or attempt % 5 == 0:
            print(
                f"[INFO] waiting for Keycloak readiness ({attempt}/{retry_attempts}): {last_error}",
                file=sys.stderr,
                flush=True,
            )
        if attempt < retry_attempts:
            time.sleep(poll_seconds)
    raise RuntimeError(
        f"Keycloak did not become ready at the configured readiness URL "
        f"after {retry_attempts} checks ({last_error})"
    )


def get_admin_token():
    if not ADMIN_PASSWORD:
        raise RuntimeError("KEYCLOAK_ADMIN_PASSWORD is not set")
    code, payload = request(
        "POST",
        "/realms/master/protocol/openid-connect/token",
        body={"grant_type": "password", "client_id": "admin-cli", "username": ADMIN_USER, "password": ADMIN_PASSWORD},
        form=True,
    )
    if code != 200 or not isinstance(payload, dict) or not payload.get("access_token"):
        raise RuntimeError(f"Keycloak admin authentication failed (HTTP {code})")
    return payload["access_token"]


def sync_audience_mapper(token, client_uuid, *, canonical_name, repair_name, audience):
    code, mappers = request("GET", f"/admin/realms/{REALM}/clients/{client_uuid}/protocol-mappers/models", token=token)
    if code != 200 or not isinstance(mappers, list):
        raise RuntimeError(f"Unable to query Keycloak protocol mappers (HTTP {code})")
    audience_mappers = [m for m in mappers if m.get("name") in {canonical_name, repair_name} and m.get("protocol") == "openid-connect" and m.get("protocolMapper") == "oidc-audience-mapper"]
    audience_mapper = next((m for m in audience_mappers if m.get("name") == canonical_name and m.get("id")), None)
    if audience_mapper is None:
        audience_mapper = next((m for m in audience_mappers if m.get("id")), None)
    mapper_payload = {"protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper", "config": {"included.custom.audience": audience, "included.client.audience": "", "id.token.claim": "false", "access.token.claim": "true", "access.tokenResponse.claim": "false"}}
    if audience_mapper:
        mapper_id = audience_mapper["id"]
        mapper_payload["id"] = mapper_id
        mapper_payload["name"] = audience_mapper["name"]
        code, _ = request("PUT", f"/admin/realms/{REALM}/clients/{client_uuid}/protocol-mappers/models/{mapper_id}", token=token, body=mapper_payload)
        if code != 204:
            raise RuntimeError(f"Unable to update {audience} audience mapper (HTTP {code})")
        if audience_mapper["name"] == repair_name:
            print(f"[OK] updated repaired {audience} audience mapper (malformed canonical mapper ignored)")
        else:
            print(f"[OK] updated {audience} audience mapper")
    else:
        malformed_canonical = any(m.get("name") == canonical_name and not m.get("id") for m in audience_mappers)
        mapper_payload["name"] = repair_name if malformed_canonical else canonical_name
        code, _ = request("POST", f"/admin/realms/{REALM}/clients/{client_uuid}/protocol-mappers/models", token=token, body=mapper_payload)
        if code != 201:
            raise RuntimeError(f"Unable to create {audience} audience mapper (HTTP {code})")
        if malformed_canonical:
            print(f"[OK] created repaired {audience} audience mapper; malformed canonical mapper was left untouched")
        else:
            print(f"[OK] created {audience} audience mapper")


def sync_api_audience_mapper(token, client_uuid):
    sync_audience_mapper(token, client_uuid, canonical_name=API_AUDIENCE_MAPPER_NAME, repair_name=API_AUDIENCE_REPAIR_MAPPER_NAME, audience="api-service")


def sync_ai_audience_mapper(token, client_uuid):
    sync_audience_mapper(token, client_uuid, canonical_name=AI_AUDIENCE_MAPPER_NAME, repair_name=AI_AUDIENCE_REPAIR_MAPPER_NAME, audience="ai-platform")


def sync_storage_audience_mapper(token, client_uuid):
    sync_audience_mapper(token, client_uuid, canonical_name=STORAGE_AUDIENCE_MAPPER_NAME, repair_name=STORAGE_AUDIENCE_REPAIR_MAPPER_NAME, audience="storage-service")


def sync_mail_audience_mapper(token, client_uuid):
    # Preserve the Mail API audience and its existing authorization checks.
    sync_audience_mapper(token, client_uuid, canonical_name=MAIL_AUDIENCE_MAPPER_NAME, repair_name=MAIL_AUDIENCE_REPAIR_MAPPER_NAME, audience="mail-service")




MCP_OPTIONAL_SCOPE_CONFIG = {
    "shopno-agent:read": {
        "description": "Optional read-only access to the signed-in user's approved Shopno Agent browser tab.",
        "consent_text": "Shopno Agent read access: view the browser tab you explicitly attach and approve.",
    },
    "shopno-agent:write": {
        "description": "Optional browser interaction access for the signed-in user's approved Shopno Agent tab.",
        "consent_text": "Shopno Agent write access: navigate, click, type, and interact with the browser tab you explicitly approve.",
    },
}


def sync_mcp_scope_audience_mapper(token, scope_uuid, scope_name):
    """Put the dedicated MCP audience only on the optional scope being requested."""
    code, mappers = request(
        "GET",
        f"/admin/realms/{REALM}/client-scopes/{scope_uuid}/protocol-mappers/models",
        token=token,
    )
    if code != 200 or not isinstance(mappers, list):
        raise RuntimeError(f"Unable to query protocol mappers for {scope_name} (HTTP {code})")
    mapper = next(
        (
            item for item in mappers
            if item.get("name") == MCP_AUDIENCE_MAPPER_NAME
            and item.get("protocol") == "openid-connect"
            and item.get("protocolMapper") == "oidc-audience-mapper"
        ),
        None,
    )
    payload = {
        "name": MCP_AUDIENCE_MAPPER_NAME,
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
    if mapper:
        payload["id"] = mapper["id"]
        code, _ = request(
            "PUT",
            f"/admin/realms/{REALM}/client-scopes/{scope_uuid}/protocol-mappers/models/{mapper['id']}",
            token=token,
            body=payload,
        )
        if code != 204:
            raise RuntimeError(f"Unable to update MCP audience mapper for {scope_name} (HTTP {code})")
    else:
        code, _ = request(
            "POST",
            f"/admin/realms/{REALM}/client-scopes/{scope_uuid}/protocol-mappers/models",
            token=token,
            body=payload,
        )
        if code != 201:
            raise RuntimeError(f"Unable to create MCP audience mapper for {scope_name} (HTTP {code})")


def sync_optional_mcp_scopes(token, client_uuid, client_id):
    """Create consent-visible optional Agent scopes and scope their JWT audience."""
    # Remove the legacy client-level mapper: it would put the MCP audience on
    # every token for this client, including ordinary website sign-ins.
    code, client_mappers = request(
        "GET",
        f"/admin/realms/{REALM}/clients/{client_uuid}/protocol-mappers/models",
        token=token,
    )
    if code != 200 or not isinstance(client_mappers, list):
        raise RuntimeError(f"Unable to inspect legacy MCP client mappers (HTTP {code})")
    for mapper in client_mappers:
        if (
            mapper.get("name") in {MCP_AUDIENCE_MAPPER_NAME, MCP_AUDIENCE_REPAIR_MAPPER_NAME}
            and mapper.get("protocol") == "openid-connect"
            and mapper.get("protocolMapper") == "oidc-audience-mapper"
            and mapper.get("id")
        ):
            code, _ = request(
                "DELETE",
                f"/admin/realms/{REALM}/clients/{client_uuid}/protocol-mappers/models/{mapper['id']}",
                token=token,
            )
            if code != 204:
                raise RuntimeError(f"Unable to remove legacy client-level MCP audience mapper (HTTP {code})")

    # The Agent is authorized only through the Shopnoltd Web client. Never
    # grant its optional scopes to the separate generic web-portal client.
    if client_id != "shopnoltd-web":
        print(f"[OK] removed any legacy client-level MCP audience from {client_id}; no Agent scopes attached")
        return

    code, client = request("GET", f"/admin/realms/{REALM}/clients/{client_uuid}", token=token)
    if code != 200 or not isinstance(client, dict):
        raise RuntimeError(f"Unable to inspect {client_id} before consent configuration (HTTP {code})")
    if not client.get("consentRequired"):
        client["consentRequired"] = True
        code, _ = request("PUT", f"/admin/realms/{REALM}/clients/{client_uuid}", token=token, body=client)
        if code != 204:
            raise RuntimeError(f"Unable to require explicit OAuth consent for {client_id} (HTTP {code})")

    code, client_scopes = request("GET", f"/admin/realms/{REALM}/client-scopes", token=token)
    if code != 200 or not isinstance(client_scopes, list):
        raise RuntimeError(f"Unable to list Keycloak client scopes (HTTP {code})")

    for scope_name, settings in MCP_OPTIONAL_SCOPE_CONFIG.items():
        scope = next((item for item in client_scopes if item.get("name") == scope_name), None)
        attributes = dict((scope or {}).get("attributes") or {})
        attributes.update({
            "include.in.token.scope": "true",
            "display.on.consent.screen": "true",
            "consent.screen.text": settings["consent_text"],
        })
        scope_payload = {
            "name": scope_name,
            "description": settings["description"],
            "protocol": "openid-connect",
            "attributes": attributes,
        }
        if scope and scope.get("id"):
            scope_uuid = scope["id"]
            code, _ = request(
                "PUT",
                f"/admin/realms/{REALM}/client-scopes/{scope_uuid}",
                token=token,
                body={**scope, **scope_payload},
            )
            if code != 204:
                raise RuntimeError(f"Unable to update optional scope {scope_name} (HTTP {code})")
        else:
            code, _ = request(
                "POST",
                f"/admin/realms/{REALM}/client-scopes",
                token=token,
                body=scope_payload,
            )
            if code != 201:
                raise RuntimeError(f"Unable to create optional scope {scope_name} (HTTP {code})")
            code, refreshed_scopes = request("GET", f"/admin/realms/{REALM}/client-scopes", token=token)
            if code != 200 or not isinstance(refreshed_scopes, list):
                raise RuntimeError(f"Unable to verify newly-created scope {scope_name} (HTTP {code})")
            scope = next((item for item in refreshed_scopes if item.get("name") == scope_name), None)
            if not scope or not scope.get("id"):
                raise RuntimeError(f"New optional scope {scope_name} was not persisted")
            scope_uuid = scope["id"]
            client_scopes = refreshed_scopes

        sync_mcp_scope_audience_mapper(token, scope_uuid, scope_name)

        code, optional_scopes = request(
            "GET",
            f"/admin/realms/{REALM}/clients/{client_uuid}/optional-client-scopes",
            token=token,
        )
        if code != 200 or not isinstance(optional_scopes, list):
            raise RuntimeError(f"Unable to inspect optional scopes for {client_id} (HTTP {code})")
        if not any(item.get("id") == scope_uuid for item in optional_scopes):
            code, _ = request(
                "PUT",
                f"/admin/realms/{REALM}/clients/{client_uuid}/optional-client-scopes/{scope_uuid}",
                token=token,
            )
            if code != 204:
                raise RuntimeError(f"Unable to attach optional scope {scope_name} to {client_id} (HTTP {code})")

    # Verify the client is consent-gated and both scopes are optional, not default.
    verify_code, verified_client = request("GET", f"/admin/realms/{REALM}/clients/{client_uuid}", token=token)
    if verify_code != 200 or not isinstance(verified_client, dict) or not verified_client.get("consentRequired"):
        raise RuntimeError("Keycloak OAuth consent requirement did not persist")
    code, optional_scopes = request(
        "GET",
        f"/admin/realms/{REALM}/clients/{client_uuid}/optional-client-scopes",
        token=token,
    )
    if code != 200 or not isinstance(optional_scopes, list):
        raise RuntimeError(f"Unable to verify optional Agent scopes (HTTP {code})")
    names = {item.get("name") for item in optional_scopes}
    missing = set(MCP_OPTIONAL_SCOPE_CONFIG) - names
    if missing:
        raise RuntimeError(f"Optional Agent scopes were not attached: {sorted(missing)}")
    code, default_scopes = request(
        "GET",
        f"/admin/realms/{REALM}/clients/{client_uuid}/default-client-scopes",
        token=token,
    )
    if code != 200 or not isinstance(default_scopes, list):
        raise RuntimeError(f"Unable to verify default scopes (HTTP {code})")
    if set(MCP_OPTIONAL_SCOPE_CONFIG) & {item.get("name") for item in default_scopes}:
        raise RuntimeError("An Agent scope was incorrectly attached as a default scope")
    code, remaining_mappers = request(
        "GET",
        f"/admin/realms/{REALM}/clients/{client_uuid}/protocol-mappers/models",
        token=token,
    )
    if code != 200 or not isinstance(remaining_mappers, list):
        raise RuntimeError(f"Unable to verify client-level MCP audience removal (HTTP {code})")
    if any(item.get("name") in {MCP_AUDIENCE_MAPPER_NAME, MCP_AUDIENCE_REPAIR_MAPPER_NAME} for item in remaining_mappers):
        raise RuntimeError("Legacy client-level MCP audience mapper is still present")
    print("[OK] shopnoltd-web has consent-gated optional shopno-agent:read and shopno-agent:write scopes")
    print("[OK] shopno-agent-mcp audience is emitted only by the requested optional Agent scopes")


def sync_mcp_scopes_only():
    """Run the Agent OAuth-scope reconciliation without changing SMTP or social login."""
    wait_for_keycloak_ready()
    token = get_admin_token()
    query = urllib.parse.urlencode({"clientId": "shopnoltd-web"})
    code, clients = request("GET", f"/admin/realms/{REALM}/clients?{query}", token=token)
    if code != 200 or not isinstance(clients, list) or not clients or not clients[0].get("id"):
        raise RuntimeError(f"Unable to find the shopnoltd-web Keycloak client (HTTP {code})")
    sync_optional_mcp_scopes(token, clients[0]["id"], "shopnoltd-web")


def sync_client(token, client_id):
    config = CLIENT_CONFIG[client_id]
    required_redirect_uris = config["redirect_uris"]
    required_web_origins = config["web_origins"]
    query = urllib.parse.urlencode({"clientId": client_id})
    code, clients = request("GET", f"/admin/realms/{REALM}/clients?{query}", token=token)
    if code != 200 or not isinstance(clients, list):
        raise RuntimeError(f"Unable to query Keycloak client (HTTP {code})")
    if clients:
        client = clients[0]
        client_uuid = client["id"]
        client["redirectUris"] = sorted(set((client.get("redirectUris") or []) + required_redirect_uris))
        client["webOrigins"] = sorted(set((client.get("webOrigins") or []) + required_web_origins))
        # Keep password grants disabled. Keycloak represents OAuth Device
        # Authorization as a client attribute, not a ClientRepresentation field.
        client["directAccessGrantsEnabled"] = False
        attributes = device_authorization_attributes(client.get("attributes"), client_id)
        attributes["pkce.code.challenge.method"] = "S256"
        attributes["post.logout.redirect.uris"] = POST_LOGOUT_REDIRECT_URIS[client_id]
        client["attributes"] = attributes
        code, _ = request("PUT", f"/admin/realms/{REALM}/clients/{client_uuid}", token=token, body=client)
        if code != 204:
            raise RuntimeError(f"Unable to update Keycloak client (HTTP {code})")
        sync_api_audience_mapper(token, client_uuid)
        sync_ai_audience_mapper(token, client_uuid)
        sync_storage_audience_mapper(token, client_uuid)
        sync_mail_audience_mapper(token, client_uuid)
        sync_optional_mcp_scopes(token, client_uuid, client_id)
        print(f"[OK] synchronized {client_id} with api-service, ai-platform, storage-service, mail-service and shopno-agent-mcp JWT audiences")
    else:
        payload = {"clientId": client_id, "publicClient": True, "protocol": "openid-connect", "standardFlowEnabled": True, "directAccessGrantsEnabled": False, "redirectUris": required_redirect_uris, "webOrigins": required_web_origins, "attributes": device_authorization_attributes({"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": POST_LOGOUT_REDIRECT_URIS[client_id]}, client_id)}
        code, _ = request("POST", f"/admin/realms/{REALM}/clients", token=token, body=payload)
        if code != 201:
            raise RuntimeError(f"Unable to create Keycloak client (HTTP {code})")
        code, clients = request("GET", f"/admin/realms/{REALM}/clients?{query}", token=token)
        if code != 200 or not isinstance(clients, list) or not clients:
            raise RuntimeError(f"Unable to re-query newly-created Keycloak client (HTTP {code})")
        client_uuid = clients[0]["id"]
        sync_api_audience_mapper(token, client_uuid)
        sync_ai_audience_mapper(token, client_uuid)
        sync_storage_audience_mapper(token, client_uuid)
        sync_mail_audience_mapper(token, client_uuid)
        sync_optional_mcp_scopes(token, client_uuid, client_id)
        print(f"[OK] created {client_id} client")
        print(f"[OK] synchronized {client_id} with api-service, ai-platform, storage-service, mail-service and shopno-agent-mcp JWT audiences")



    # Read the persisted client back from Keycloak so a successful PUT is not
    # mistaken for a completed redirect-URI repair.
    verify_code, verified_client = request("GET", f"/admin/realms/{REALM}/clients/{client_uuid}", token=token)
    if verify_code != 200 or not isinstance(verified_client, dict):
        raise RuntimeError(f"Unable to verify persisted Keycloak client {client_id} (HTTP {verify_code})")
    missing_redirects = sorted(set(required_redirect_uris) - set(verified_client.get("redirectUris") or []))
    missing_origins = sorted(set(required_web_origins) - set(verified_client.get("webOrigins") or []))
    if missing_redirects or missing_origins:
        raise RuntimeError(
            f"Keycloak client {client_id} is missing redirect URIs {missing_redirects} "
            f"or web origins {missing_origins}"
        )
    expected_device_grant = "true" if client_id == "shopnoltd-web" else "false"
    actual_device_grant = (verified_client.get("attributes") or {}).get(
        DEVICE_AUTHORIZATION_GRANT_ATTRIBUTE, "false"
    ).lower()
    if actual_device_grant != expected_device_grant:
        raise RuntimeError(
            f"Keycloak client {client_id} device authorization grant attribute did not persist "
            f"(expected {expected_device_grant}, got {actual_device_grant})"
        )
    print(f"[OK] verified persisted redirect URIs, web origins and device authorization setting for {client_id}")



def sync_realm_smtp(token):
    """Configure Keycloak password-recovery email through Shopnoltd's existing Brevo relay."""
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = os.environ.get("SMTP_PORT", "").strip()
    smtp_user = os.environ.get("SMTP_USERNAME", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "")
    sender = os.environ.get("SMTP_ENVELOPE_FROM", "").strip()
    if not all((smtp_host, smtp_port, smtp_user, smtp_password, sender)):
        raise RuntimeError("SMTP relay configuration is incomplete; refusing to enable password recovery without mail delivery settings")

    expected = {
        "host": smtp_host,
        "port": smtp_port,
        "from": sender,
        "envelopeFrom": sender,
        "auth": "true",
        "user": smtp_user,
        "password": smtp_password,
        "starttls": "true",
        "ssl": "false",
    }
    code, realm = request("GET", f"/admin/realms/{REALM}", token=token)
    if code != 200 or not isinstance(realm, dict):
        raise RuntimeError(f"Unable to read Keycloak realm settings before SMTP reconciliation (HTTP {code})")

    # Preserve all existing realm settings; change only password-recovery enablement
    # and the SMTP transport configuration required to deliver reset/action emails.
    realm["resetPasswordAllowed"] = True
    realm["smtpServer"] = expected
    code, _ = request("PUT", f"/admin/realms/{REALM}", token=token, body=realm)
    if code not in (200, 204):
        raise RuntimeError(f"Unable to configure Keycloak password-recovery SMTP (HTTP {code})")

    verify_code, verified_realm = request("GET", f"/admin/realms/{REALM}", token=token)
    if verify_code != 200 or not isinstance(verified_realm, dict):
        raise RuntimeError(f"Unable to verify persisted Keycloak SMTP settings (HTTP {verify_code})")
    persisted = verified_realm.get("smtpServer") or {}
    public_fields = ("host", "port", "from", "envelopeFrom", "auth", "user", "starttls", "ssl")
    mismatches = [field for field in public_fields if str(persisted.get(field, "")) != expected[field]]
    if mismatches or not verified_realm.get("resetPasswordAllowed"):
        raise RuntimeError(
            "Keycloak password-recovery SMTP settings did not persist as expected "
            f"(mismatched fields: {mismatches}, reset_password_allowed={bool(verified_realm.get('resetPasswordAllowed'))})"
        )
    print("[OK] verified persisted Keycloak password-recovery SMTP settings (relay, sender, authentication, STARTTLS)")
    print("[OK] Keycloak Forgot Password is enabled; no user accounts or credentials were changed")


LOGIN_FIRST_BROKER_FLOW = "shopnoltd social login existing users only"
LOGIN_ONLY_DISABLED_AUTHENTICATORS = {
    "idp-create-user-if-unique",
    "idp-confirm-link",
    "idp-username-password-form",
}
LOGIN_ONLY_REQUIRED_AUTHENTICATORS = {"idp-email-verification"}


def ensure_login_first_broker_flow(token):
    """Require email ownership verification for existing users without a Shopnoltd password prompt."""
    code, flows = request("GET", f"/admin/realms/{REALM}/authentication/flows", token=token)
    if code != 200 or not isinstance(flows, list):
        raise RuntimeError(f"Unable to inspect Keycloak authentication flows (HTTP {code})")

    if not any(flow.get("alias") == LOGIN_FIRST_BROKER_FLOW for flow in flows):
        source = urllib.parse.quote("first broker login", safe="")
        code, _ = request(
            "POST",
            f"/admin/realms/{REALM}/authentication/flows/{source}/copy",
            token=token,
            body={"newName": LOGIN_FIRST_BROKER_FLOW},
        )
        if code not in (201, 409):
            raise RuntimeError(f"Unable to create social Login first-broker flow (HTTP {code})")

    code, flows = request("GET", f"/admin/realms/{REALM}/authentication/flows", token=token)
    if code != 200 or not isinstance(flows, list):
        raise RuntimeError(f"Unable to verify Keycloak authentication flows (HTTP {code})")
    if not any(flow.get("alias") == LOGIN_FIRST_BROKER_FLOW for flow in flows):
        raise RuntimeError("Social Login first-broker flow was not created")

    encoded_alias = urllib.parse.quote(LOGIN_FIRST_BROKER_FLOW, safe="")
    code, executions = request(
        "GET",
        f"/admin/realms/{REALM}/authentication/flows/{encoded_alias}/executions",
        token=token,
    )
    if code != 200 or not isinstance(executions, list):
        raise RuntimeError(f"Unable to inspect social Login first-broker flow (HTTP {code})")

    # Keycloak's executions endpoint returns nested subflow executions recursively.
    # Existing-account ownership is proven by Keycloak's email action link, not by
    # re-entering the Shopnoltd password. Never allow account creation in this flow.
    required_policies = {
        **{provider: "DISABLED" for provider in LOGIN_ONLY_DISABLED_AUTHENTICATORS},
        **{provider: "REQUIRED" for provider in LOGIN_ONLY_REQUIRED_AUTHENTICATORS},
    }
    found_authenticators = set()
    updates = []
    for execution in executions:
        provider_id = execution.get("providerId")
        if provider_id in required_policies:
            found_authenticators.add(provider_id)
            expected_requirement = required_policies[provider_id]
            if execution.get("requirement") != expected_requirement:
                updated = dict(execution)
                updated["requirement"] = expected_requirement
                updates.append(updated)

    missing = set(required_policies) - found_authenticators
    if missing:
        raise RuntimeError(
            "Keycloak Login-only flow is missing required email-verification policy executions: "
            + ", ".join(sorted(missing))
        )

    # Keycloak expects one AuthenticationExecutionInfoRepresentation per PUT,
    # not the complete list returned by GET.
    for execution in updates:
        code, _ = request(
            "PUT",
            f"/admin/realms/{REALM}/authentication/flows/{encoded_alias}/executions",
            token=token,
            body=execution,
        )
        if code not in (200, 204):
            raise RuntimeError(
                "Unable to enforce Login-only policy for execution "
                f"'{execution.get('id')}' (HTTP {code})"
            )

    print("[OK] social Login flow requires email verification and disables password re-authentication and automatic account creation")

def sync_social_provider(token, alias, provider, first_broker_flow_alias="first broker login", *, hide_on_login=False):
    client_id = os.environ.get(provider["clientIdEnv"], "").strip()
    client_secret = os.environ.get(provider["clientSecretEnv"], "").strip()
    if not client_id or not client_secret:
        return False
    payload = {
        "alias": alias,
        "providerId": provider["providerId"],
        "enabled": True,
        # Show the primary provider on the login page. Keep the dedicated
        # signup alias hidden to avoid duplicate buttons; it remains available
        # only to the explicit signup flow.
        "hideOnLogin": hide_on_login,
        "trustEmail": provider.get("trustEmail", True),
        "storeToken": False,
        "firstBrokerLoginFlowAlias": first_broker_flow_alias,
        "config": {
            "clientId": client_id,
            "clientSecret": client_secret,
            "defaultScope": provider["scope"],
        },
    }
    code, _ = request("GET", f"/admin/realms/{REALM}/identity-provider/instances/{alias}", token=token)
    if code == 200:
        code, _ = request("PUT", f"/admin/realms/{REALM}/identity-provider/instances/{alias}", token=token, body=payload)
        if code not in (200, 204):
            raise RuntimeError(f"Unable to update {alias} identity provider (HTTP {code})")
        print(f"[OK] synchronized {alias} identity provider")
    else:
        code, _ = request("POST", f"/admin/realms/{REALM}/identity-provider/instances", token=token, body=payload)
        if code != 201:
            raise RuntimeError(f"Unable to create {alias} identity provider (HTTP {code})")
        print(f"[OK] created {alias} identity provider")
    return True


def sync_social_providers(token):
    configured = [
        (alias, provider)
        for alias, provider in SOCIAL_PROVIDERS.items()
        if os.environ.get(provider["clientIdEnv"], "").strip()
        and os.environ.get(provider["clientSecretEnv"], "").strip()
    ]
    if not configured:
        print("[INFO] no social provider credentials configured; leaving Keycloak social providers unchanged")
        return

    ensure_login_first_broker_flow(token)
    synchronized = []
    for alias, provider in configured:
        if sync_social_provider(token, alias, provider, LOGIN_FIRST_BROKER_FLOW):
            synchronized.append(alias)
        signup_alias = "{}-signup".format(alias)
        if sync_social_provider(token, signup_alias, provider, hide_on_login=True):
            synchronized.append(signup_alias)
    print("[OK] social Login and direct Signup identity providers synchronized: " + ", ".join(synchronized))


def main():
    try:
        wait_for_keycloak_ready()
    except Exception as exc:
        print(f"[FAIL] Keycloak readiness preflight failed: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)

    last_error = None
    max_attempts = 8
    for attempt in range(1, max_attempts + 1):
        try:
            print(f"[INFO] Keycloak client sync attempt {attempt}/{max_attempts}", flush=True)
            token = get_admin_token()
            sync_realm_smtp(token)
            for client_id in CLIENT_IDS:
                sync_client(token, client_id)
            sync_social_providers(token)
            print("[OK] Keycloak client synchronization completed", flush=True)
            return
        except Exception as exc:
            last_error = exc
            print(f"[WARN] Keycloak client sync attempt {attempt}/{max_attempts} failed: {exc}", file=sys.stderr, flush=True)
            if attempt < max_attempts:
                time.sleep(3)
    print(f"[FAIL] Keycloak client sync exhausted {max_attempts} attempts: {last_error}", file=sys.stderr, flush=True)
    sys.exit(1)


if __name__ == "__main__":
    if "--mcp-scopes-only" in sys.argv:
        try:
            sync_mcp_scopes_only()
        except Exception as exc:
            print(f"[FAIL] MCP optional-scope reconciliation failed: {exc}", file=sys.stderr, flush=True)
            sys.exit(1)
    else:
        main()
