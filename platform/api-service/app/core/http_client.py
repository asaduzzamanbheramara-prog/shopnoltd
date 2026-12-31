"""Lifecycle-owned, bounded outbound HTTP client for API service proxies."""

from fastapi import HTTPException, Request
import httpx


def get_outbound_http_client(request: Request) -> httpx.AsyncClient:
    """Return the application-scoped client; never create an unbounded per-request pool."""
    client = getattr(request.app.state, "outbound_http", None)
    if client is None:
        raise HTTPException(503, "Outbound service client is not ready")
    return client
