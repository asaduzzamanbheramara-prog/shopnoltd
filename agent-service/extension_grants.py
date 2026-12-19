"""Single-use, owner-bound grants for the Shopno Agent browser extension.
Process-memory only: the Render Agent runs as one instance. A restart invalidates
outstanding grants; users can request a fresh grant. No account token is forwarded.
"""
import asyncio, hashlib, re, secrets, time
_GRANT_RE = re.compile(r"^[A-Za-z0-9_-]{40,64}$")
_GRANTS: dict[str, tuple[str, float]] = {}
_LOCK = asyncio.Lock()
DEFAULT_TTL_SECONDS = 60

async def issue_extension_grant(subject: str, ttl: int = DEFAULT_TTL_SECONDS) -> str:
    if not isinstance(subject, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", subject):
        raise ValueError("invalid owner subject")
    if isinstance(ttl, bool) or not isinstance(ttl, int) or not 1 <= ttl <= DEFAULT_TTL_SECONDS:
        raise ValueError("invalid grant lifetime")
    grant = secrets.token_urlsafe(32)
    digest = hashlib.sha256(grant.encode("ascii")).hexdigest()
    async with _LOCK:
        now = time.monotonic()
        for key, (_, expiry) in list(_GRANTS.items()):
            if expiry <= now: _GRANTS.pop(key, None)
        _GRANTS[digest] = (subject, now + ttl)
    return grant

async def consume_extension_grant(grant: str) -> str:
    if not isinstance(grant, str) or not _GRANT_RE.fullmatch(grant):
        raise ValueError("invalid extension grant")
    digest = hashlib.sha256(grant.encode("ascii")).hexdigest()
    async with _LOCK: record = _GRANTS.pop(digest, None)
    if record is None: raise ValueError("extension grant is expired, invalid, or already used")
    subject, expiry = record
    if expiry <= time.monotonic(): raise ValueError("extension grant is expired, invalid, or already used")
    return subject
