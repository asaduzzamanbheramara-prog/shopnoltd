"""Single-use, owner-bound grants for the Shopno Agent browser extension.

When AGENT_REDIS_URL is configured, grants are stored in Valkey/Redis with a
server-side TTL and atomically redeemed with GETDEL. The in-memory backend is
kept only for local development/tests when no URL is configured. A configured
but unavailable Redis backend fails closed; it never silently falls back to
process-local state.
"""
import asyncio
import hashlib
import os
import re
import secrets
import time

from redis.asyncio import Redis

_GRANT_RE = re.compile(r"^[A-Za-z0-9_-]{40,64}$")
_GRANTS: dict[str, tuple[str, float]] = {}
_LOCK = asyncio.Lock()
DEFAULT_TTL_SECONDS = 60
_REDIS_URL = os.environ.get("AGENT_REDIS_URL", "").strip()
_REDIS_CLIENT: Redis | None = None


def _redis_client() -> Redis | None:
    """Return the configured shared store; None means explicit local-memory mode."""
    global _REDIS_CLIENT
    if not _REDIS_URL:
        return None
    if _REDIS_CLIENT is None:
        _REDIS_CLIENT = Redis.from_url(
            _REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
            health_check_interval=30,
            max_connections=10,
        )
    return _REDIS_CLIENT


async def close_extension_grant_store() -> None:
    """Close the optional Redis connection pool during application shutdown."""
    global _REDIS_CLIENT
    client, _REDIS_CLIENT = _REDIS_CLIENT, None
    if client is not None:
        await client.aclose()


async def extension_grant_store_health() -> dict:
    """Return non-secret backend status and fail when configured Redis is unavailable."""
    client = _redis_client()
    if client is None:
        return {"status": "local_memory", "shared": False}
    await client.ping()
    return {"status": "connected", "shared": True}


async def issue_extension_grant(subject: str, ttl: int = DEFAULT_TTL_SECONDS) -> str:
    if not isinstance(subject, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", subject):
        raise ValueError("invalid owner subject")
    if isinstance(ttl, bool) or not isinstance(ttl, int) or not 1 <= ttl <= DEFAULT_TTL_SECONDS:
        raise ValueError("invalid grant lifetime")

    grant = secrets.token_urlsafe(32)
    digest = hashlib.sha256(grant.encode("ascii")).hexdigest()
    client = _redis_client()
    if client is not None:
        # NX prevents accidental overwrite in the astronomically unlikely event
        # of a digest collision; expiry is enforced by Valkey, not app clocks.
        created = await client.set(f"shopno:extension-grant:{digest}", subject, ex=ttl, nx=True)
        if not created:
            raise RuntimeError("could not allocate a unique extension grant")
        return grant

    async with _LOCK:
        now = time.monotonic()
        for key, (_, expiry) in list(_GRANTS.items()):
            if expiry <= now:
                _GRANTS.pop(key, None)
        _GRANTS[digest] = (subject, now + ttl)
    return grant


async def consume_extension_grant(grant: str) -> str:
    if not isinstance(grant, str) or not _GRANT_RE.fullmatch(grant):
        raise ValueError("invalid extension grant")
    digest = hashlib.sha256(grant.encode("ascii")).hexdigest()
    client = _redis_client()
    if client is not None:
        # GETDEL is atomic: only one concurrent consumer can receive the owner.
        subject = await client.getdel(f"shopno:extension-grant:{digest}")
        if not isinstance(subject, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", subject):
            raise ValueError("extension grant is expired, invalid, or already used")
        return subject

    async with _LOCK:
        record = _GRANTS.pop(digest, None)
    if record is None:
        raise ValueError("extension grant is expired, invalid, or already used")
    subject, expiry = record
    if expiry <= time.monotonic():
        raise ValueError("extension grant is expired, invalid, or already used")
    return subject
