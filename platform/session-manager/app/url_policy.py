from urllib.parse import urlsplit


ALLOWED_SESSION_HOST = "shopnoltd.dpdns.org"


def is_allowed_session_target_url(url: str) -> bool:
    """Return whether a browser session may navigate to a Shopnoltd HTTPS URL."""
    if not isinstance(url, str) or not url:
        return False
    if "\\" in url or any(char.isspace() or ord(char) < 32 for char in url):
        return False

    try:
        parts = urlsplit(url)
        host = parts.hostname
        # Accessing .port also validates malformed and out-of-range ports.
        port = parts.port
    except ValueError:
        return False

    if parts.scheme.lower() != "https" or not host:
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if port is not None and not 1 <= port <= 65535:
        return False

    normalized_host = host.lower()
    return (
        normalized_host == ALLOWED_SESSION_HOST
        or normalized_host.endswith("." + ALLOWED_SESSION_HOST)
    )
