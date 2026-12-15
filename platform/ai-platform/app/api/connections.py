import asyncio
import ipaddress
import socket
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

import aiohttp
import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import current_user, encrypt_secret, decrypt_secret, mask_secret
from app.db.models import AIConnection
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/connections", tags=["connections"])


class _PublicOnlyResolver(aiohttp.abc.AbstractResolver):
    """Resolve and pin only globally routable addresses at the actual TCP connect."""

    async def resolve(self, host, port=0, family=socket.AF_INET):
        hostname = host.rstrip(".").lower()
        try:
            try:
                literal = ipaddress.ip_address(hostname)
                addresses = [literal]
            except ValueError:
                answers = await asyncio.wait_for(
                    asyncio.to_thread(
                        socket.getaddrinfo,
                        hostname,
                        port,
                        family,
                        socket.SOCK_STREAM,
                    ),
                    timeout=5,
                )
                addresses = [ipaddress.ip_address(answer[4][0]) for answer in answers]
        except (OSError, ValueError, asyncio.TimeoutError) as exc:
            raise OSError("Destination DNS could not be safely resolved") from exc

        normalized = set()
        for address in addresses:
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
            if not address.is_global:
                raise OSError("Private and non-global IP destinations are blocked")
            normalized.add(address)
        if not normalized:
            raise OSError("Destination DNS returned no usable addresses")

        return [
            {
                "hostname": host,
                "host": str(address),
                "port": port,
                "family": socket.AF_INET6 if address.version == 6 else socket.AF_INET,
                "proto": socket.IPPROTO_TCP,
                "flags": socket.AI_NUMERICHOST,
            }
            for address in sorted(normalized, key=lambda item: (item.version, int(item)))
        ]

    async def close(self):
        return None


def _validate_local_base_url(raw: str) -> str:
    """Reject local/private destinations and unsafe URL forms for user-supplied AI endpoints."""
    parsed = urlparse(raw)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Base URL must be a public http(s) URL without credentials, query, or fragment")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".svc", ".cluster.local")):
        raise ValueError("Private and local destinations are blocked")
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            answers = socket.getaddrinfo(
                host, parsed.port or (443 if parsed.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
            addresses = {ipaddress.ip_address(answer[4][0]) for answer in answers}
        except (OSError, ValueError):
            raise ValueError("Destination DNS could not be safely resolved")
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private and non-global IP destinations are blocked")
    return raw.rstrip("/")


class ConnectionCreate(BaseModel):
    kind: str = Field(pattern="^(github|local)$")
    name: str = Field(min_length=1, max_length=120)
    base_url: str | None = None
    secret: str | None = None
    config: dict = Field(default_factory=dict)


class ConnectionUpdate(BaseModel):
    name: str | None = None
    base_url: str | None = None
    secret: str | None = None
    config: dict | None = None
    is_active: bool | None = None


def _out(c: AIConnection) -> dict:
    return {
        "id": str(c.id), "kind": c.kind, "name": c.name, "base_url": c.base_url,
        "config": c.config, "is_active": c.is_active,
        "secret_masked": mask_secret(decrypt_secret(c.secret_encrypted)) if c.secret_encrypted else "",
        "last_tested_at": c.last_tested_at, "last_test_status": c.last_test_status,
        "last_test_message": c.last_test_message,
    }


async def _owned(connection_id: uuid.UUID, user: dict, db: AsyncSession) -> AIConnection:
    c = (await db.execute(select(AIConnection).where(
        AIConnection.id == connection_id, AIConnection.user_id == str(user.get("sub"))
    ))).scalar_one_or_none()
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Connection not found")
    return c


@router.get("")
async def list_connections(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AIConnection).where(
        AIConnection.user_id == str(user.get("sub"))
    ).order_by(AIConnection.name.asc()))
    return [_out(c) for c in result.scalars().all()]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_connection(body: ConnectionCreate, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    if body.kind == "github" and not body.secret:
        raise HTTPException(400, "GitHub access token is required")
    if body.kind == "local":
        if not body.base_url:
            raise HTTPException(400, "Local server base URL is required")
        try:
            body.base_url = _validate_local_base_url(body.base_url)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    c = AIConnection(
        user_id=str(user.get("sub")), kind=body.kind, name=body.name.strip(),
        base_url=body.base_url.rstrip("/") if body.base_url else None,
        secret_encrypted=encrypt_secret(body.secret) if body.secret else None,
        config=body.config,
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.patch("/{connection_id}")
async def update_connection(connection_id: uuid.UUID, body: ConnectionUpdate, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    c = await _owned(connection_id, user, db)
    if body.name is not None: c.name = body.name.strip()
    if body.base_url is not None:
        if c.kind == "local":
            try:
                c.base_url = _validate_local_base_url(body.base_url)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
        else:
            c.base_url = body.base_url.rstrip("/")
    if body.secret: c.secret_encrypted = encrypt_secret(body.secret)
    if body.config is not None: c.config = body.config
    if body.is_active is not None: c.is_active = body.is_active
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.delete("/{connection_id}", status_code=204)
async def delete_connection(connection_id: uuid.UUID, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    c = await _owned(connection_id, user, db)
    await db.delete(c)
    await db.commit()


@router.post("/{connection_id}/test")
async def test_connection(connection_id: uuid.UUID, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    c = await _owned(connection_id, user, db)
    try:
        if c.kind == "github":
            token = decrypt_secret(c.secret_encrypted or "")
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get("https://api.github.com/user", headers={
                    "Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
                    "X-GitHub-Api-Version": "2022-11-28",
                })
                r.raise_for_status()
                data = r.json()
            msg = f"Connected as {data.get('login', 'GitHub user')}"
        else:
            headers = {}
            if c.secret_encrypted:
                headers["Authorization"] = f"Bearer {decrypt_secret(c.secret_encrypted)}"
            # Validate the configured URL, then enforce the same policy inside the
            # resolver used by the actual TCP connector. aiohttp keeps the original
            # hostname for HTTP Host and TLS SNI while connecting to the validated IP.
            _validate_local_base_url(c.base_url or "")
            connector = aiohttp.TCPConnector(
                resolver=_PublicOnlyResolver(),
                use_dns_cache=False,
                family=socket.AF_UNSPEC,
            )
            timeout = aiohttp.ClientTimeout(total=10, connect=5, sock_connect=5)
            async with aiohttp.ClientSession(
                connector=connector, timeout=timeout, trust_env=False
            ) as client:
                async with client.get(
                    f"{c.base_url}/models",
                    headers=headers,
                    allow_redirects=False,
                ) as response:
                    response.raise_for_status()
                    status_code = response.status
            msg = f"Local OpenAI-compatible server reachable ({status_code})"
        c.last_tested_at = datetime.now(timezone.utc)
        c.last_test_status = "ok"; c.last_test_message = msg
        await db.commit()
        return {"ok": True, "status": "ok", "message": msg}
    except Exception as exc:
        c.last_tested_at = datetime.now(timezone.utc)
        c.last_test_status = "error"; c.last_test_message = str(exc)[:1000]
        await db.commit()
        return {"ok": False, "status": "error", "message": str(exc)[:1000]}


@router.get("/{connection_id}/github/repos")
async def github_repos(connection_id: uuid.UUID, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    c = await _owned(connection_id, user, db)
    if c.kind != "github": raise HTTPException(400, "Not a GitHub connection")
    token = decrypt_secret(c.secret_encrypted or "")
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get("https://api.github.com/user/repos?per_page=100&sort=updated",
            headers={"Accept":"application/vnd.github+json","Authorization":f"Bearer {token}","X-GitHub-Api-Version":"2022-11-28"})
        r.raise_for_status()
        return [{"full_name": x["full_name"], "default_branch": x.get("default_branch"), "private": x.get("private")} for x in r.json()]


@router.get("/{connection_id}/github/file")
async def github_file(connection_id: uuid.UUID, repo: str, path: str, ref: str | None = None, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    c = await _owned(connection_id, user, db)
    if c.kind != "github": raise HTTPException(400, "Not a GitHub connection")
    token = decrypt_secret(c.secret_encrypted or "")
    url = f"https://api.github.com/repos/{repo}/contents/{path.lstrip('/')}"
    params = {"ref": ref} if ref else {}
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(url, params=params, headers={"Accept":"application/vnd.github.raw+json","Authorization":f"Bearer {token}","X-GitHub-Api-Version":"2022-11-28"})
        r.raise_for_status()
        return {"repo": repo, "path": path, "ref": ref, "content": r.text}


class GithubWrite(BaseModel):
    repo: str
    path: str
    content: str
    message: str = Field(min_length=1, max_length=200)
    branch: str
    sha: str | None = None
    approved: bool = False


@router.put("/{connection_id}/github/file")
async def github_write_file(connection_id: uuid.UUID, body: GithubWrite, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    if not body.approved:
        raise HTTPException(409, "Explicit approval is required before writing to GitHub")
    c = await _owned(connection_id, user, db)
    if c.kind != "github": raise HTTPException(400, "Not a GitHub connection")
    token = decrypt_secret(c.secret_encrypted or "")
    import base64
    payload = {"message": body.message, "content": base64.b64encode(body.content.encode()).decode(), "branch": body.branch}
    if body.sha: payload["sha"] = body.sha
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.put(f"https://api.github.com/repos/{body.repo}/contents/{body.path.lstrip('/')}",
            json=payload, headers={"Accept":"application/vnd.github+json","Authorization":f"Bearer {token}","X-GitHub-Api-Version":"2022-11-28"})
        r.raise_for_status()
        data = r.json()
    return {"ok": True, "commit": data.get("commit", {}).get("sha"), "content": data.get("content", {}).get("path")}
