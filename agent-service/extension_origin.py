"""Fail-closed origin policy for the Shopno Agent browser extension."""

import re
from urllib.parse import urlsplit

_EXTENSION_ID = re.compile(r"^[a-p]{32}$")


def is_allowed_extension_origin(origin: str, allowed_ids: list[str]) -> bool:
    """Accept only an exact Chrome extension origin whose ID is explicitly allowlisted."""
    if not isinstance(origin, str) or not isinstance(allowed_ids, list) or not allowed_ids:
        return False
    try:
        parsed = urlsplit(origin)
        port = parsed.port
    except ValueError:
        return False
    if parsed.scheme != "chrome-extension" or not parsed.netloc:
        return False
    if parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password or port:
        return False
    extension_id = parsed.netloc
    if not _EXTENSION_ID.fullmatch(extension_id):
        return False
    configured = {item.strip() for item in allowed_ids if isinstance(item, str)}
    return extension_id in configured
