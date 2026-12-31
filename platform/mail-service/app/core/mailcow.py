import httpx

from app.core.config import settings


def _configured_api_url() -> str:
    url = settings.mailcow_api_url.strip().rstrip("/")
    # The API key is sent in a request header; never transmit it over
    # plaintext HTTP, including when a provider URL is accidentally misconfigured.
    if not url:
        raise RuntimeError("Mailcow API URL is not configured")
    if not url.startswith("https://") or url == "https://":
        raise RuntimeError("Mailcow API URL must use HTTPS")
    return url


def _configured_api_key() -> str:
    key = settings.mailcow_api_key.strip()
    if not key or key.lower().startswith("change_me") or key.lower() in {"placeholder", "changeme", "your_api_key"}:
        raise RuntimeError("Mailcow API key is not configured")
    return key


async def call_mailcow(action: str, payload: dict) -> object:
    api_key = _configured_api_key()
    api_url = _configured_api_url()
    async with httpx.AsyncClient() as c:
        r = await c.post(
            f"{api_url}/{action}",
            json=payload,
            headers={"X-API-Key": api_key},
            timeout=30,
        )
    r.raise_for_status()
    return r.json()
