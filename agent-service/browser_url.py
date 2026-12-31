"""Canonical URL helpers for safe Agent browser tab reuse."""
from urllib.parse import urlparse


def canonical_http_url(raw: str) -> str:
    """Normalize equivalent HTTP(S) URLs without changing path or query semantics."""
    try:
        parsed = urlparse(str(raw))
        scheme = parsed.scheme.lower()
        if scheme not in {"http", "https"} or not parsed.hostname:
            return ""
        host = parsed.hostname.lower()
        port = parsed.port
        if port == (443 if scheme == "https" else 80):
            port = None
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        netloc = host + (f":{port}" if port is not None else "")
        return parsed._replace(scheme=scheme, netloc=netloc, path=parsed.path or "/").geturl()
    except (TypeError, ValueError):
        return ""
