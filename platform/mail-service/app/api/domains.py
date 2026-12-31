from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.config import settings
from app.core.mailcow import call_mailcow
from app.core.security import verify_token, verify_token_admin
from app.models.models import Domain
from app.schemas.schemas import DomainIn, DomainOwnerIn

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token_admin(creds.credentials)


async def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token(creds.credentials)


def _require_mailcow_success(response: object) -> None:
    # Mailcow may return HTTP 2xx while reporting an application-level failure.
    if not isinstance(response, list) or not response:
        raise RuntimeError("Mailcow did not confirm domain creation")
    if any(not isinstance(item, dict) or item.get("type") != "success" for item in response):
        raise RuntimeError("Mailcow did not confirm domain creation")


@router.post("", status_code=201)
async def add(body: DomainIn, user=Depends(admin), s: AsyncSession = Depends(db)):
    # SMTP relays send mail but cannot host/provision domains or IMAP mailboxes.
    # Refuse before touching the database or provider unless a real mailbox
    # hosting API has explicitly been configured.
    if settings.mail_provider.strip().lower() != "mailcow":
        raise HTTPException(
            503,
            "mail domain provisioning is unavailable: configured mail provider does not support mailbox hosting",
        )
    d = Domain(tenant_id=user.get("tenant_id", "default"), name=body.name, active=False)
    s.add(d)
    try:
        # Flush first to detect local uniqueness conflicts before mutating Mailcow.
        await s.flush()
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "mail domain already exists") from exc

    try:
        response = await call_mailcow("add/domain", {"domain": body.name, "active": "1"})
        _require_mailcow_success(response)
        d.active = True
        await s.commit()
        await s.refresh(d)
    except Exception as exc:
        await s.rollback()
        # Do not return provider response bodies, URLs, or credentials to callers.
        raise HTTPException(502, "mail domain provider provisioning failed") from exc

    return {"id": d.id, "name": d.name, "active": bool(d.active)}


@router.get("/mine")
async def list_mine(user=Depends(current_user), s: AsyncSession = Depends(db)):
    user_id = str(user.get("sub", "")).strip()
    if not user_id:
        raise HTTPException(401, "invalid user identity")
    res = await s.execute(
        select(Domain).where(Domain.owner_user_id == user_id).order_by(Domain.created_at.asc())
    )
    return [
        {"id": d.id, "name": d.name, "active": bool(d.active), "is_free": bool(d.is_free)}
        for d in res.scalars().all()
    ]


@router.patch("/{domain_id}/owner")
async def assign_owner(
    domain_id: str,
    body: DomainOwnerIn,
    user=Depends(admin),
    s: AsyncSession = Depends(db),
):
    owner_user_id = (body.owner_user_id or "").strip() or None
    domain = (
        await s.execute(select(Domain).where(Domain.id == domain_id))
    ).scalar_one_or_none()
    if domain is None:
        raise HTTPException(404, "mail domain not found")
    if body.is_free and owner_user_id:
        existing = (
            await s.execute(
                select(Domain).where(
                    Domain.owner_user_id == owner_user_id,
                    Domain.is_free.is_(True),
                    Domain.id != domain_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(409, "user already has a free email domain")
    domain.owner_user_id = owner_user_id
    # An unassigned domain cannot retain a user free entitlement.
    domain.is_free = bool(body.is_free and owner_user_id)
    try:
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "user already has a free email domain") from exc
    await s.refresh(domain)
    return {
        "id": domain.id,
        "name": domain.name,
        "owner_user_id": domain.owner_user_id,
        "is_free": bool(domain.is_free),
        "active": bool(domain.active),
    }


@router.get("")
async def list_(user=Depends(admin), s: AsyncSession = Depends(db)):
    res = await s.execute(select(Domain))
    return [
        {
            "id": d.id,
            "name": d.name,
            "owner_user_id": d.owner_user_id,
            "is_free": bool(d.is_free),
            "active": bool(d.active),
        }
        for d in res.scalars().all()
    ]
