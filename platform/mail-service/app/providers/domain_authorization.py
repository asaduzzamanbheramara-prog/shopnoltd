"""Short-lived, operation-scoped HMAC authorization for verified customer domains."""
import base64
import hashlib
import hmac
import json
import re
import time

from app.core.config import settings


def issue_domain_authorization(domain: str, tenant_id: str, owner_user_id: str, operation_id: str, action: str) -> str:
    key = settings.dms_domain_authorization_key.strip()
    if len(key) < 32:
        raise RuntimeError("DMS domain authorization is not configured")
    domain = domain.strip().lower().rstrip(".")
    if not re.fullmatch(r"(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}", domain):
        raise ValueError("invalid verified domain")
    if not tenant_id or not owner_user_id or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{7,127}", operation_id):
        raise ValueError("invalid domain authorization scope")
    if action not in {"create", "password_change"}:
        raise ValueError("invalid domain authorization action")
    now = int(time.time())
    claims = {
        "iss": "shopnoltd-mail-service",
        "aud": "dms-mail-provisioner",
        "domain": domain,
        "tenant_id": tenant_id,
        "owner_user_id": owner_user_id,
        "operation_id": operation_id,
        "action": action,
        "iat": now,
        "exp": now + 180,
    }
    payload = base64.urlsafe_b64encode(json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()).rstrip(b"=")
    signature = hmac.new(key.encode(), payload, hashlib.sha256).digest()
    return payload.decode() + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
