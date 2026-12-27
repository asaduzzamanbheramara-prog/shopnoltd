import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import realm_roles, verify_token

router = APIRouter(prefix="/admin/reset-email-status")
bearer = HTTPBearer()


async def platform_admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    user = await verify_token(creds.credentials)
    if "platform_admin" not in realm_roles(user):
        raise HTTPException(403, "platform_admin role required")
    return user


def env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise HTTPException(503, f"{name} is not configured")
    return value


async def keycloak_users(client):
    base = os.getenv("RESET_STATUS_KEYCLOAK_URL", "https://auth.shopnoltd.dpdns.org").rstrip("/")
    token = await client.post(
        f"{base}/realms/shopnoltd/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": env("RESET_STATUS_CLIENT_ID"),
            "client_secret": env("RESET_STATUS_CLIENT_SECRET"),
        },
    )
    token.raise_for_status()
    headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
    users, first = [], 0
    while True:
        page = await client.get(
            f"{base}/admin/realms/shopnoltd/users",
            params={"first": first, "max": 200},
            headers=headers,
        )
        page.raise_for_status()
        rows = page.json()
        users += rows
        if len(rows) < 200:
            return users
        first += 200


async def brevo_events(client):
    # Never mix unrelated transactional mail with password-reset reporting.
    # The sending workflow must attach this exact Brevo tag to every reset email.
    reset_tag = env("RESET_STATUS_BREVO_TAG")
    headers = {"api-key": env("BREVO_API_KEY")}
    events, offset = [], 0
    while offset < 20000:
        page = await client.get(
            "https://api.brevo.com/v3/smtp/statistics/events",
            params={"days": 30, "limit": 2500, "offset": offset, "sort": "desc"},
            headers=headers,
        )
        page.raise_for_status()
        rows = page.json().get("events", [])
        events += rows
        if len(rows) < 2500:
            break
        offset += 2500
    # Keep only events carrying the dedicated reset tag. Brevo payloads may
    # expose either `tag` or `tags`; require exact equality in both forms.
    def has_reset_tag(event):
        tags = event.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        return event.get("tag") == reset_tag or reset_tag in tags

    return [event for event in events if has_reset_tag(event)]


@router.get("")
async def status(response: Response, _=Depends(platform_admin)):
    response.headers["Cache-Control"] = "no-store"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            users = await keycloak_users(client)
            events = await brevo_events(client)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Keycloak or Brevo request failed") from exc
    # Brevo returns events newest first. Keep the latest reset-tagged event
    # per address; event severity ranking can incorrectly let an old bounce
    # override a later successful delivery.
    best = {}
    for event in events:
        email = str(event.get("email", "")).strip().lower()
        if email and email not in best:
            best[email] = event.get("event", "unknown")
    return [
        {
            "id": u["id"],
            "email": u.get("email"),
            "mail": best.get((u.get("email") or "").lower(), "none"),
            "password_pending": "UPDATE_PASSWORD" in u.get("requiredActions", []),
        }
        for u in users
        if not u.get("username", "").startswith("service-account-")
    ]
