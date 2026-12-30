"""Small, dependency-light security primitives for paid traffic delivery."""
import hashlib
import hmac
import re
import secrets
import time


def publisher_referrer_matches(referer_host: str, registered_domain: str) -> bool:
    """Match a registered domain and its subdomains, never lookalike suffixes."""
    host = (referer_host or "").strip().lower().rstrip(".")
    domain = (registered_domain or "").strip().lower().rstrip(".")
    return bool(host and domain and (host == domain or host.endswith("." + domain)))


def mint_click_token(
    campaign_id: str,
    zone_id: str,
    ip: str,
    secret: str,
    timestamp: int | None = None,
) -> str:
    """Mint a unique, short-lived, IP-bound publisher click token."""
    if not secret:
        raise ValueError("Traffic signing secret is required")
    ts = str(int(time.time()) if timestamp is None else int(timestamp))
    nonce = secrets.token_hex(16)
    value = f"{campaign_id}:{zone_id}:{ts}:{nonce}:{ip}"
    mac = hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()
    return f"{ts}.{nonce}.{mac}"


def verify_click_token(
    campaign_id: str,
    zone_id: str,
    token: str,
    ip: str,
    secret: str,
    now: int | None = None,
) -> bool:
    """Verify nonce-bearing tokens and briefly accept unexpired legacy tokens."""
    if not secret:
        return False
    # Bound attacker-controlled input before parsing integers or computing HMACs.
    # Current Unix timestamps fit in 10 digits; allow headroom for clock/test fixtures.
    if not isinstance(token, str) or len(token) > 128:
        return False
    parts = token.split(".")
    if len(parts) == 3:
        ts, nonce, mac = parts
        if not re.fullmatch(r"[0-9a-f]{32}", nonce):
            return False
        value = f"{campaign_id}:{zone_id}:{ts}:{nonce}:{ip}"
    elif len(parts) == 2:  # Compatibility for links issued before nonce tokens.
        ts, mac = parts
        value = f"{campaign_id}:{zone_id}:{ts}:{ip}"
    else:
        return False
    if not (1 <= len(ts) <= 12) or not ts.isascii() or not ts.isdigit() or not re.fullmatch(r"[0-9a-f]{64}", mac):
        return False
    current = int(time.time()) if now is None else int(now)
    age = current - int(ts)
    expected = hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()
    return 0 <= age <= 600 and hmac.compare_digest(mac, expected)
