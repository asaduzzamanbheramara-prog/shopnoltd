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
    return events


# Higher number wins when one address has several events.
RANK = {"requests": 1, "deferred": 2, "softBounces": 3, "delivered": 4, "opened": 5,
        "clicks": 6, "blocked": 7, "invalid": 8, "hardBounces": 9, "spam": 10}


@router.get("")
async def status(response: Response, _=Depends(platform_admin)):
    response.headers["Cache-Control"] = "no-store"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            users = await keycloak_users(client)
            events = await brevo_events(client)
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Keycloak or Brevo request failed") from exc
    best = {}
    for event in events:
        email, name = str(event.get("email", "")).lower(), event.get("event")
        if RANK.get(name, 0) > RANK.get(best.get(email), 0):
            best[email] = name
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
