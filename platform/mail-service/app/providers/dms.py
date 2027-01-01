"""Authenticated client for the in-cluster DMS provisioning agent.

The agent is intentionally a separate, narrowly-scoped service. This client never
falls back to Mailcow or SMTP and never logs mailbox credentials.
"""
import re

import httpx

from app.core.config import settings


class DMSProvisioningError(RuntimeError):
    """Raised when DMS has not confirmed a mailbox operation."""


def _configured() -> tuple[str, str]:
    url = settings.dms_provisioner_url.strip().rstrip("/")
    token = settings.dms_provisioner_token.strip()
    if not url or not token or token in {"CHANGE_ME", "CHANGE_ME_DMS_TOKEN"}:
        raise DMSProvisioningError("DMS provisioning agent is not configured")
    if not url.startswith("https://") and not url.startswith("http://"):
        raise DMSProvisioningError("DMS provisioning agent URL is invalid")
    return url, token


async def create_mailbox(address: str, password: str, quota_mb: int) -> dict:
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+", address):
        raise DMSProvisioningError("mailbox address is invalid")
    if not password or len(password) < 16:
        raise DMSProvisioningError("mailbox password does not meet minimum length")
    if quota_mb <= 0:
        raise DMSProvisioningError("mailbox quota must be positive")

    url, token = _configured()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as client:
            response = await client.post(
                f"{url}/v1/mailboxes",
                headers={"Authorization": f"Bearer {token}"},
                json={"address": address, "password": password, "quota_mb": quota_mb},
            )
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise DMSProvisioningError("DMS provisioning agent did not confirm mailbox creation") from exc

    if not isinstance(result, dict) or result.get("status") != "created" or result.get("address") != address:
        raise DMSProvisioningError("DMS provisioning agent did not confirm mailbox creation")
    return {"status": "created", "address": address}
