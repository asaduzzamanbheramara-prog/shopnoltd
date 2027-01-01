"""Authenticated client for the in-cluster DMS provisioning agent.

The agent is intentionally a separate, narrowly-scoped service. This client never
falls back to Mailcow or SMTP and never logs mailbox credentials.
"""
import re
from urllib.parse import urlsplit

import httpx

from app.core.config import settings


class DMSProvisioningError(RuntimeError):
    """Raised when DMS has not confirmed a mailbox operation."""


def _configured() -> tuple[str, str, str]:
    url = settings.dms_provisioner_url.strip().rstrip("/")
    token = settings.dms_provisioner_token.strip()
    ca_bundle = settings.dms_provisioner_ca_bundle.strip()
    if not url or not token or token in {"CHANGE_ME", "CHANGE_ME_DMS_TOKEN"}:
        raise DMSProvisioningError("DMS provisioning agent is not configured")

    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        # The bearer token must never be sent to an arbitrary host. The agent is
        # an in-cluster service. Passwords and bearer tokens must never traverse
        # the pod network over plaintext HTTP.
        internal_service = hostname.endswith(".svc") or hostname.endswith(".svc.cluster.local")
        if (
            parsed.scheme != "https"
            or not internal_service
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.port == 0
        ):
            raise ValueError("invalid internal service URL")
    except ValueError as exc:
        raise DMSProvisioningError("DMS provisioning agent URL is invalid") from exc
    return url, token, ca_bundle


async def create_mailbox(address: str, password: str, quota_mb: int, operation_id: str, domain_authorization: str = "") -> dict:
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+", address):
        raise DMSProvisioningError("mailbox address is invalid")
    if not password or len(password) < 16:
        raise DMSProvisioningError("mailbox password does not meet minimum length")
    if quota_mb <= 0:
        raise DMSProvisioningError("mailbox quota must be positive")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{7,127}", operation_id):
        raise DMSProvisioningError("mailbox operation ID is invalid")

    url, token, ca_bundle = _configured()
    try:
        timeout = httpx.Timeout(connect=3.0, read=15.0, write=15.0, pool=3.0)
        async with httpx.AsyncClient(
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
            verify=ca_bundle or True,
        ) as client:
            response = await client.post(
                f"{url}/v1/mailboxes",
                headers={"Authorization": f"Bearer {token}"},
                json={"address": address, "password": password, "quota_mb": quota_mb, "operation_id": operation_id, "domain_authorization": domain_authorization},
            )
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise DMSProvisioningError("DMS provisioning agent did not confirm mailbox creation") from exc

    if (not isinstance(result, dict) or result.get("status") != "created"
            or result.get("address") != address or result.get("operation_id") != operation_id):
        raise DMSProvisioningError("DMS provisioning agent did not confirm mailbox creation")
    return {"status": "created", "address": address, "operation_id": operation_id}


async def change_mailbox_password(address: str, password: str, operation_id: str, domain_authorization: str) -> dict:
    """Change an existing DMS mailbox password; never logs or returns the secret."""
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+", address):
        raise DMSProvisioningError("mailbox address is invalid")
    if not password or len(password) < 16 or len(password) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in password):
        raise DMSProvisioningError("mailbox password does not meet policy")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{7,127}", operation_id):
        raise DMSProvisioningError("mailbox operation ID is invalid")

    url, token, ca_bundle = _configured()
    try:
        timeout = httpx.Timeout(connect=3.0, read=15.0, write=15.0, pool=3.0)
        async with httpx.AsyncClient(
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
            verify=ca_bundle or True,
        ) as client:
            response = await client.post(
                f"{url}/v1/mailboxes/password",
                headers={"Authorization": f"Bearer {token}"},
                json={"address": address, "password": password, "operation_id": operation_id, "domain_authorization": domain_authorization},
            )
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise DMSProvisioningError("DMS password change was not confirmed") from exc

    if (not isinstance(result, dict) or result.get("status") != "updated"
            or result.get("address") != address or result.get("operation_id") != operation_id):
        raise DMSProvisioningError("DMS password change was not confirmed")
    return {
        "status": "updated",
        "address": address,
        "operation_id": operation_id,
        "replayed": bool(result.get("replayed", False)),
    }
