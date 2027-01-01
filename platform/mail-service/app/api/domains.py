import re
import secrets
from datetime import datetime, timezone

import dns.asyncresolver
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.security import oauth2_scheme, verify_token, verify_token_admin
from app.models.models import Domain
from app.schemas.schemas import DomainIn

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token_admin(creds.credentials)


async def current_user(token: str = Depends(oauth2_scheme)):
    return await verify_token(token)


def _identity(user: dict) -> tuple[str, str]:
    tenant_id = str(user.get("tenant_id") or "").strip()
    user_id = str(user.get("sub") or "").strip()
    if not tenant_id or not user_id:
        raise HTTPException(401, "authenticated tenant and user identity are required")
    return tenant_id, user_id


def _normalize_domain(value: str) -> str:
    candidate = value.strip().rstrip(".").lower()
    try:
        candidate = candidate.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise HTTPException(422, "domain name is invalid") from exc
    if len(candidate) > 253 or not re.fullmatch(
        r"(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",
        candidate,
    ):
        raise HTTPException(422, "enter a valid fully qualified domain name")
    if candidate in {"shopnoltd.dpdns.org", "dpdns.org", "localhost"}:
        raise HTTPException(422, "this platform domain cannot be registered as a customer mail domain")
    return candidate


@router.post("", status_code=201)
async def add(body: DomainIn, user=Depends(current_user), s: AsyncSession = Depends(db)):
    """Register a customer domain; registration alone does not activate mail service."""
    tenant_id, user_id = _identity(user)
    name = _normalize_domain(body.name)
    existing = (await s.execute(select(Domain).where(Domain.name == name))).scalar_one_or_none()
    if existing:
        if existing.tenant_id != tenant_id or existing.owner_user_id != user_id:
            raise HTTPException(409, "domain is already registered")
        return {
            "id": existing.id,
            "name": existing.name,
            "verification_status": existing.verification_status,
            "txt_name": f"_shopnoltd-verify.{existing.name}",
            "txt_value": existing.verification_token,
        }
    token = secrets.token_urlsafe(32)
    domain = Domain(
        tenant_id=tenant_id,
        owner_user_id=user_id,
        name=name,
        active=False,
        verification_token=token,
        verification_status="pending",
    )
    s.add(domain)
    try:
        await s.commit()
        await s.refresh(domain)
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "domain is already registered") from exc
    return {
        "id": domain.id,
        "name": domain.name,
        "verification_status": domain.verification_status,
        "txt_name": f"_shopnoltd-verify.{domain.name}",
        "txt_value": token,
    }


@router.post("/{domain_id}/verify")
async def verify_domain(domain_id: str, user=Depends(current_user), s: AsyncSession = Depends(db)):
    tenant_id, user_id = _identity(user)
    domain = (
        await s.execute(
            select(Domain).where(
                Domain.id == domain_id,
                Domain.tenant_id == tenant_id,
                Domain.owner_user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if domain is None:
        raise HTTPException(404, "domain not found")
    if domain.verification_status == "verified":
        return {"id": domain.id, "name": domain.name, "verification_status": "verified"}
    if not domain.verification_token:
        raise HTTPException(409, "domain verification token is unavailable")
    try:
        answers = await dns.asyncresolver.resolve(
            f"_shopnoltd-verify.{domain.name}", "TXT", lifetime=5.0, search=False
        )
        expected = domain.verification_token
        found = any(
            b"".join(record.strings).decode("utf-8", errors="ignore") == expected
            for record in answers
        )
    except (dns.exception.DNSException, OSError):
        found = False
    if not found:
        raise HTTPException(409, "DNS TXT verification record was not found; retry after publishing it")
    domain.verification_status = "verified"
    domain.verified_at = datetime.now(timezone.utc)
    await s.commit()
    return {"id": domain.id, "name": domain.name, "verification_status": "verified"}


@router.get("/mine")
async def list_mine(user=Depends(current_user), s: AsyncSession = Depends(db)):
    tenant_id, user_id = _identity(user)
    res = await s.execute(
        select(Domain).where(Domain.tenant_id == tenant_id, Domain.owner_user_id == user_id)
    )
    return [
        {
            "id": d.id,
            "name": d.name,
            "active": d.active,
            "verification_status": d.verification_status,
            "verified_at": d.verified_at.isoformat() if d.verified_at else None,
        }
        for d in res.scalars().all()
    ]


@router.get("")
async def list_(user=Depends(admin), s: AsyncSession = Depends(db)):
    """List only domains visible to the authenticated administrator's tenant."""
    tenant_id = str(user.get("tenant_id") or "").strip()
    if not tenant_id:
        raise HTTPException(401, "authenticated tenant identity is required")
    res = await s.execute(select(Domain).where(Domain.tenant_id == tenant_id))
    return [
        {"id": d.id, "name": d.name, "active": d.active,
         "owner_user_id": d.owner_user_id, "verification_status": d.verification_status}
        for d in res.scalars().all()
    ]
