"""Bound authenticated WebSocket lifetime by the JWT expiry."""
import math
import time
from typing import Any


def calculate_socket_deadline(
    claims: dict[str, Any], max_seconds: int, now: float | None = None
) -> float:
    """Return the earlier of the configured socket cap and verified JWT expiry.

    Missing, non-numeric, non-finite, or already-expired JWT expiries fail closed.
    """
    current = time.time() if now is None else float(now)
    expiry = claims.get("exp")
    if isinstance(expiry, bool) or not isinstance(expiry, (int, float)):
        raise ValueError("token expiry is required")
    if not math.isfinite(float(expiry)) or expiry <= current:
        raise ValueError("token is expired or has an invalid expiry")
    if isinstance(max_seconds, bool) or not isinstance(max_seconds, int) or max_seconds <= 0:
        raise ValueError("socket lifetime must be a positive integer")
    return min(current + max_seconds, float(expiry))
