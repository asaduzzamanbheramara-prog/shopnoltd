"""Single-use, owner-bound grants for the Shopno Agent browser extension."""
import hashlib
import json
import re
import secrets
import time
from typing import Any

_GRANT_RE = re.compile(r"^[A-Za-z0-9_-]{40,64}$")
_PREFIX = "shopno:extension:grant:"
DEFAULT_TTL_SECONDS = 60


def _key(grant: str) -> str:
    if not isinstance(grant, str) or not _GRANT_RE.fullmatch(grant):
        raise ValueError("invalid extension grant")
    return _PREFIX + hashlib.sha256(grant.encode("ascii")).hexdigest()


async def issue_extension_grant(redis: Any, subject: str, ttl: int = DEFAULT_TTL_SECONDS) -> str:
    """Create a high-entropy bearer grant; only its SHA-256 digest is stored."""
    if not isinstance(subject, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", subject):
        raise ValueError("invalid owner subject")
    if isinstance(ttl, bool) or not isinstance(ttl, int) or not 1 <= ttl <= DEFAULT_TTL_SECONDS:
        raise ValueError("invalid grant lifetime")
    grant = secrets.token_urlsafe(32)
    payload = json.dumps({"sub": subject, "issued_at": int(time.time())}, separators=(",", ":"))
    stored = await redis.set(_key(grant), payload, ex=ttl, nx=True)
    if not stored:
        raise RuntimeError("could not allocate extension grant")
    return grant


async def consume_extension_grant(redis: Any, grant: str) -> str:
    """Atomically redeem once. Redis GETDEL prevents concurrent/replayed redemption."""
    raw = await redis.getdel(_key(grant))
    if raw is None:
        raise ValueError("extension grant is expired, invalid, or already used")
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid extension grant payload") from exc
    subject = payload.get("sub") if isinstance(payload, dict) else None
    if not isinstance(subject, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", subject):
        raise ValueError("invalid extension grant owner")
    return subject
