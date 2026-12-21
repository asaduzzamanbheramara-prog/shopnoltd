"""Startup dependency readiness helpers for Shopnoltd services."""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable

log = logging.getLogger(__name__)


def _safe_error_detail(exc: Exception) -> str:
    """Keep actionable driver errors while removing credentials/connection URLs."""
    detail = str(exc)
    detail = re.sub(r"(?i)(postgres(?:ql)?(?:\\+asyncpg)?://)[^\\s\"']+", r"\\1[redacted]", detail)
    detail = re.sub(r"(?i)(password|passwd|pwd)=([^&\\s]+)", r"\\1=[redacted]", detail)
    return detail[:240]


async def wait_for_dependencies(
    service_name: str,
    database_check: Callable[[], Awaitable[None]],
    redis_client,
    *,
    max_attempts: int = 60,
    initial_delay: float = 1.0,
    max_delay: float = 10.0,
) -> None:
    """Wait for PostgreSQL and Redis, logging which dependency is unavailable.

    Exception messages are deliberately omitted from retry logs to avoid
    exposing connection strings or credentials.
    """
    delay = initial_delay
    for attempt in range(1, max_attempts + 1):
        failed_dependency = None
        error_type = None
        try:
            await database_check()
        except Exception as exc:
            failed_dependency = "PostgreSQL"
            error_type = type(exc).__name__
            error_detail = _safe_error_detail(exc)
        if failed_dependency is None:
            try:
                await redis_client.ping()
            except Exception as exc:
                failed_dependency = "Redis"
                error_type = type(exc).__name__
                error_detail = _safe_error_detail(exc)

        if failed_dependency is None:
            if attempt > 1:
                log.info(
                    "%s startup dependencies became ready after %d attempts",
                    service_name,
                    attempt,
                )
            return

        if attempt >= max_attempts:
            log.error(
                "%s startup failed: %s readiness check raised %s after %d attempts",
                service_name,
                failed_dependency,
                error_type,
                attempt,
            )
            raise RuntimeError(
                f"{service_name} startup failed: {failed_dependency} readiness check "
                f"raised {error_type} after {attempt} attempts"
            )

        log.warning(
            "%s %s readiness check failed (%s: %s; attempt %d/%d); retrying in %.1fs",
            service_name,
            failed_dependency,
            error_type,
            error_detail,
            attempt,
            max_attempts,
            delay,
        )
        await asyncio.sleep(delay)
        delay = min(delay * 2, max_delay)
