from urllib.parse import urlparse

import httpx

from app.core.config import settings


def _configured_provider() -> tuple[str, str]:
    api_key = settings.mailcow_api_key.strip()
    raw_url = settings.mailcow_api_url.strip()
    if (
        not api_key
        or api_key.lower().startswith("change_me")
        or api_key.lower() in {"placeholder", "changeme", "your_api_key"}
    ):
        raise RuntimeError("Mailcow API key is not configured")

    parsed = urlparse(raw_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError("Mailcow API URL must be a valid HTTPS base URL")
    return raw_url.rstrip("/"), api_key


async def call_mailcow(action: str, payload: dict) -> object:
    # Keep provider access opt-in and fail closed. Redirects are disabled so an
    # API key is never forwarded to a different host through an HTTP redirect.
    base_url, api_key = _configured_provider()
    if action not in {"add/mailbox"}:
        raise ValueError("Unsupported Mailcow action")

    async with httpx.AsyncClient(follow_redirects=False, timeout=30) as client:
        response = await client.post(
            f"{base_url}/{action}",
            json=payload,
            headers={"X-API-Key": api_key},
        )
    response.raise_for_status()
    return response.json()
