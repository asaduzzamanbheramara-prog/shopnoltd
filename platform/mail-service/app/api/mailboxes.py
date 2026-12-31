import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.mailcow import call_mailcow
from app.core.config import settings
from app.core.security import oauth2_scheme, verify_token, verify_token_admin
from app.models.models import Domain, Mailbox
from app.schemas.schemas import MailboxIn, MailboxOwnerIn

router = APIRouter()


async def db():
    async with SessionLocal() as s:
        yield s


async def admin(token: str = Depends(oauth2_scheme)):
    return await verify_token_admin(token)


async def current_user(token: str = Depends(oauth2_scheme)):
    return await verify_token(token)


@router.get("/mine")
async def list_mine(user=Depends(current_user), s: AsyncSession = Depends(db)):
    user_id = str(user.get("sub", "")).strip()
    if not user_id:
        raise HTTPException(401, "invalid user identity")
    res = await s.execute(select(Mailbox).where(Mailbox.owner_user_id == user_id))
    return [
        {
            "id": m.id,
            "address": m.full_address,
            "quota_mb": m.quota_mb,
            "active": m.active,
            "owner_user_id": m.owner_user_id,
            "is_free": bool(m.is_free),
        }
        for m in res.scalars().all()
    ]


def _require_mailcow_success(response: object) -> None:
    # Mailcow's add/mailbox endpoint returns a list of result objects. HTTP 2xx
    # alone is insufficient: Mailcow can report application-level failures in JSON.
    if not isinstance(response, list) or not response:
        raise RuntimeError("Mailcow did not confirm mailbox creation")
    if any(not isinstance(item, dict) or item.get("type") != "success" for item in response):
        raise RuntimeError("Mailcow did not confirm mailbox creation")


@router.post("/{domain_id}", status_code=201)
async def add(domain_id: str, body: MailboxIn, user=Depends(admin), s: AsyncSession = Depends(db)):
    d = (await s.execute(select(Domain).where(Domain.id == domain_id))).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "domain not found")

    if body.quota_mb <= 0:
        raise HTTPException(422, "quota_mb must be positive")
    if body.is_free and not body.owner_user_id:
        raise HTTPException(422, "a free mailbox must be assigned to a user")
    if body.is_free and (d.owner_user_id != body.owner_user_id or not d.is_free):
        raise HTTPException(409, "free mailbox must belong to the user's free email domain")
    if not d.active:
        raise HTTPException(409, "mail domain is inactive")

    # The currently deployed MAIL_PROVIDER=smtp (Brevo) supports outbound
    # delivery only; it cannot provision IMAP mailboxes. Fail closed instead
    # of creating a local mailbox record that has no real provider inbox.
    if settings.mail_provider.strip().lower() != "mailcow":
        raise HTTPException(
            503,
            "mailbox provisioning is unavailable: configured mail provider does not support mailbox hosting",
        )

    # A random provider password is intentionally never disclosed. Until a
    # verified owner activation/reset flow exists, creating even a disabled
    # provider mailbox would strand an unusable account. Keep this capability
    # disabled by default and fail before DB/provider mutation.
    if not settings.mailbox_activation_enabled:
        raise HTTPException(
            503,
            "mailbox provisioning is unavailable: verified owner activation is not configured",
        )

    full = f"{body.local_part}@{d.name}"
    mailbox = Mailbox(
        tenant_id=user.get("tenant_id", "default"),
        owner_user_id=body.owner_user_id,
        is_free=body.is_free,
        domain_id=d.id,
        local_part=body.local_part,
        full_address=full,
        quota_mb=body.quota_mb,
        active=False,
    )
    s.add(mailbox)

    # Never use a shared/default password. This credential is deliberately not
    # returned or logged; a separate verified activation/reset flow is required
    # before this endpoint can be used for self-service signup.
    password = secrets.token_urlsafe(32)
    try:
        await s.flush()
        response = await call_mailcow(
            "add/mailbox",
            {
                "local_part": body.local_part,
                "domain": d.name,
                "password": password,
                "password2": password,
                "quota": body.quota_mb,
                "active": "0",
            },
        )
        _require_mailcow_success(response)
        # Provider creation is not account activation. Keep the mailbox disabled
        # until the owner completes a verified password/activation flow.
        mailbox.active = False
        await s.commit()
        await s.refresh(mailbox)
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "mailbox already exists") from exc
    except Exception as exc:
        await s.rollback()
        # Do not expose provider errors or credentials to the caller. A failed
        # provider request must never be reported as a successfully-created box.
        raise HTTPException(502, "mailbox provider provisioning failed") from exc

    return {"id": mailbox.id, "address": full, "active": False, "status": "pending_activation", "activation_required": True}


@router.patch("/{mailbox_id}/owner")
async def assign_owner(
    mailbox_id: str,
    body: MailboxOwnerIn,
    user=Depends(admin),
    s: AsyncSession = Depends(db),
):
    owner_user_id = (body.owner_user_id or "").strip() or None
    mailbox = (
        await s.execute(select(Mailbox).where(Mailbox.id == mailbox_id))
    ).scalar_one_or_none()
    if not mailbox:
        raise HTTPException(404, "mailbox not found")
    if body.is_free and owner_user_id:
        domain = (
            await s.execute(select(Domain).where(Domain.id == mailbox.domain_id))
        ).scalar_one_or_none()
        if domain is None or domain.owner_user_id != owner_user_id or not domain.is_free:
            raise HTTPException(409, "free mailbox must belong to the user's free email domain")
        existing = (
            await s.execute(
                select(Mailbox).where(
                    Mailbox.owner_user_id == owner_user_id,
                    Mailbox.is_free.is_(True),
                    Mailbox.id != mailbox_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(409, "user already has a free mailbox")
    mailbox.owner_user_id = owner_user_id
    # An unassigned mailbox cannot retain a user free entitlement.
    mailbox.is_free = bool(body.is_free and owner_user_id)
    try:
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "user already has a free mailbox") from exc
    await s.refresh(mailbox)
    return {
        "id": mailbox.id,
        "address": mailbox.full_address,
        "owner_user_id": mailbox.owner_user_id,
        "is_free": bool(mailbox.is_free),
    }


@router.get("/{domain_id}")
async def list_mb(
    domain_id: str,
    user=Depends(admin),
    s: AsyncSession = Depends(db),
):
    res = await s.execute(select(Mailbox).where(Mailbox.domain_id == domain_id))
    return [
        {
            "id": m.id,
            "address": m.full_address,
            "quota_mb": m.quota_mb,
            "active": m.active,
            "owner_user_id": m.owner_user_id,
            "is_free": bool(m.is_free),
        }
        for m in res.scalars().all()
    ]
