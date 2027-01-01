import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.config import settings
from app.core.mailcow import call_mailcow
from app.providers.dms import DMSProvisioningError, create_mailbox as create_dms_mailbox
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


def _tenant_id(user: dict) -> str:
    tenant_id = str(user.get("tenant_id") or "").strip()
    if not tenant_id:
        raise HTTPException(401, "authenticated tenant identity is required")
    return tenant_id


@router.get("/mine")
async def list_mine(user=Depends(current_user), s: AsyncSession = Depends(db)):
    user_id = str(user.get("sub", "")).strip()
    tenant_id = _tenant_id(user)
    if not user_id:
        raise HTTPException(401, "invalid user identity")
    res = await s.execute(
        select(Mailbox).where(
            Mailbox.owner_user_id == user_id,
            Mailbox.tenant_id == tenant_id,
        )
    )
    return [
        {"id": m.id, "address": m.full_address, "quota_mb": m.quota_mb, "active": m.active, "status": m.provisioning_status}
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
    provider_name = settings.mail_provider.strip().lower()
    if provider_name not in {"mailcow", "dms"}:
        raise HTTPException(503, "mailbox provisioning is not configured for the active mail provider")

    tenant_id = _tenant_id(user)
    d = (
        await s.execute(
            select(Domain).where(Domain.id == domain_id, Domain.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if not d:
        # Do not reveal whether a domain belonging to another tenant exists.
        raise HTTPException(404, "domain not found")

    if body.quota_mb <= 0:
        raise HTTPException(422, "quota_mb must be positive")

    # Owner assignment needs a trusted tenant-directory lookup. Until that
    # integration exists, never accept a caller-supplied identity as verified.
    if body.owner_user_id:
        raise HTTPException(503, "verified tenant membership lookup is not configured")

    full = f"{body.local_part}@{d.name}"
    mailbox = Mailbox(
        tenant_id=tenant_id,
        owner_user_id=None,
        domain_id=d.id,
        local_part=body.local_part,
        full_address=full,
        quota_mb=body.quota_mb,
        active=False,
        provisioning_status="pending",
    )
    s.add(mailbox)

    # Never use a shared/default password. This credential is deliberately not
    # returned or logged; a separate verified activation/reset flow is required
    # before this endpoint can be used for self-service signup.
    password = secrets.token_urlsafe(32)
    try:
        await s.flush()
        if provider_name == "dms":
            await create_dms_mailbox(full, password, body.quota_mb)
        else:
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
        # Provider creation is not user activation: the generated credential is
        # never disclosed. Persist a non-active state until a verified activation
        # or password-reset flow is implemented.
        mailbox.provisioning_status = "activation_pending"
        await s.commit()
        await s.refresh(mailbox)
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "mailbox already exists") from exc
    except DMSProvisioningError as exc:
        await s.rollback()
        raise HTTPException(503, "DMS mailbox provisioning is unavailable or unconfirmed") from exc
    except Exception as exc:
        await s.rollback()
        # Do not expose provider errors or credentials to the caller. A failed
        # provider request must never be reported as a successfully-created box.
        raise HTTPException(502, "mailbox provider provisioning failed") from exc

    return {
        "id": mailbox.id,
        "address": full,
        "active": False,
        "status": mailbox.provisioning_status,
        "activation_required": True,
    }


@router.patch("/{mailbox_id}/owner")
async def assign_owner(
    mailbox_id: str,
    body: MailboxOwnerIn,
    user=Depends(admin),
    s: AsyncSession = Depends(db),
):
    # A trusted tenant user-directory lookup is required before changing ownership.
    raise HTTPException(503, "verified tenant membership lookup is not configured")


@router.get("/{domain_id}")
async def list_mb(
    domain_id: str,
    user=Depends(admin),
    s: AsyncSession = Depends(db),
):
    tenant_id = _tenant_id(user)
    domain = (
        await s.execute(
            select(Domain).where(Domain.id == domain_id, Domain.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if not domain:
        raise HTTPException(404, "domain not found")
    res = await s.execute(select(Mailbox).where(
        Mailbox.domain_id == domain_id, Mailbox.tenant_id == tenant_id
    ))
    return [
        {"id": m.id, "address": m.full_address, "quota_mb": m.quota_mb, "active": m.active, "status": m.provisioning_status}
        for m in res.scalars().all()
    ]
