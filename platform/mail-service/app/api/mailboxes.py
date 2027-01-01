import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.config import settings
from app.core.mailcow import call_mailcow
from app.providers.dms import (\n    DMSProvisioningError,\n    change_mailbox_password as change_dms_mailbox_password,\n    create_mailbox as create_dms_mailbox,\n)
from app.providers.membership import lookup_active_membership
from app.core.security import oauth2_scheme, verify_token, verify_token_admin
from app.models.models import Domain, Mailbox
from app.schemas.schemas import MailboxIn, MailboxOwnerIn, MailboxPasswordChangeIn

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
async def add(
    domain_id: str,
    body: MailboxIn,
    response: Response,
    user=Depends(admin),
    s: AsyncSession = Depends(db),
):
    tenant_id = _tenant_id(user)
    d = (
        await s.execute(
            select(Domain).where(Domain.id == domain_id, Domain.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if not d:
        raise HTTPException(404, "domain not found")
    if body.quota_mb <= 0:
        raise HTTPException(422, "quota_mb must be positive")
    if body.owner_user_id:
        raise HTTPException(503, "verified tenant membership lookup is not configured")

    full = f"{body.local_part}@{d.name}"
    existing = (
        await s.execute(select(Mailbox).where(Mailbox.full_address == full))
    ).scalar_one_or_none()
    if existing:
        if existing.tenant_id != tenant_id:
            raise HTTPException(409, "mailbox address is already reserved")
        response.status_code = 200
        return {
            "id": existing.id,
            "address": existing.full_address,
            "active": bool(existing.active),
            "status": existing.provisioning_status,
            "activation_required": not bool(existing.active),
            "reused": True,
        }

    provider_name = settings.mail_provider.strip().lower()
    if provider_name not in {"mailcow", "dms"}:
        raise HTTPException(503, "mailbox provisioning is not configured for the active mail provider")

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
    try:
        # Commit the stable mailbox ID before calling an external provider. The
        # ID becomes the provider operation ID; a timeout can never cause a
        # retry to generate a new mailbox identity or rotate its password.
        await s.flush()
        await s.commit()
        await s.refresh(mailbox)
    except IntegrityError as exc:
        await s.rollback()
        existing = (
            await s.execute(select(Mailbox).where(Mailbox.full_address == full))
        ).scalar_one_or_none()
        if existing and existing.tenant_id == tenant_id:
            response.status_code = 200
            return {
                "id": existing.id,
                "address": existing.full_address,
                "active": bool(existing.active),
                "status": existing.provisioning_status,
                "activation_required": not bool(existing.active),
                "reused": True,
            }
        raise HTTPException(409, "mailbox already exists") from exc

    # Never persist or return this generated credential. If the provider call
    # times out, the mailbox remains provisioning_unknown and requires explicit
    # reconciliation; retries return the existing row without another password.
    password = secrets.token_urlsafe(32)
    try:
        if provider_name == "dms":
            await create_dms_mailbox(full, password, body.quota_mb, mailbox.id)
        else:
            provider_response = await call_mailcow(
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
            _require_mailcow_success(provider_response)
    except Exception as exc:
        mailbox.provisioning_status = "provisioning_unknown"
        try:
            await s.commit()
        except Exception:
            await s.rollback()
        if isinstance(exc, DMSProvisioningError):
            raise HTTPException(503, "DMS mailbox provisioning is unavailable or unconfirmed") from exc
        raise HTTPException(502, "mailbox provider provisioning is unavailable or unconfirmed") from exc

    mailbox.provisioning_status = "activation_pending"
    try:
        await s.commit()
        await s.refresh(mailbox)
    except Exception as exc:
        await s.rollback()
        # Provider creation may already have succeeded. The durable row remains
        # pending/unknown and duplicate requests must not create another account.
        raise HTTPException(503, "mailbox state requires provider reconciliation") from exc

    return {
        "id": mailbox.id,
        "address": full,
        "active": False,
        "status": mailbox.provisioning_status,
        "activation_required": True,
        "reused": False,
    }


@router.post("/mine/{mailbox_id}/password")
async def change_my_mailbox_password(
    mailbox_id: str,
    body: MailboxPasswordChangeIn,
    user=Depends(current_user),
    s: AsyncSession = Depends(db),
):
    """Change a password only for an active mailbox owned by the authenticated user."""
    user_id = str(user.get("sub", "")).strip()
    tenant_id = _tenant_id(user)
    if not user_id:
        raise HTTPException(401, "invalid user identity")
    mailbox = (
        await s.execute(
            select(Mailbox).where(
                Mailbox.id == mailbox_id,
                Mailbox.owner_user_id == user_id,
                Mailbox.tenant_id == tenant_id,
            )
        )
    ).scalar_one_or_none()
    if not mailbox:
        raise HTTPException(404, "mailbox not found")
    if not mailbox.active or mailbox.provisioning_status != "active":
        raise HTTPException(409, "mailbox is not active")
    if settings.mail_provider.strip().lower() != "dms":
        raise HTTPException(503, "password changes are not configured for the active mail provider")

    operation_id = str(uuid.uuid4())
    try:
        result = await change_dms_mailbox_password(
            mailbox.full_address, body.password, operation_id
        )
    except DMSProvisioningError as exc:
        raise HTTPException(503, "mailbox password change is unavailable or unconfirmed") from exc
    except Exception as exc:
        raise HTTPException(503, "mailbox password change is unavailable or unconfirmed") from exc
    return {
        "status": "updated",
        "address": mailbox.full_address,
        "operation_id": operation_id,
        "replayed": bool(result.get("replayed", False)),
    }

@router.patch("/{mailbox_id}/owner")
async def assign_owner(
    mailbox_id: str,
    body: MailboxOwnerIn,
    user=Depends(admin),
    s: AsyncSession = Depends(db),
):
    tenant_id = _tenant_id(user)
    mailbox = (
        await s.execute(
            select(Mailbox).where(Mailbox.id == mailbox_id, Mailbox.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if not mailbox:
        raise HTTPException(404, "mailbox not found")
    try:
        membership = await lookup_active_membership(body.owner_user_id)
    except Exception as exc:
        raise HTTPException(503, "tenant membership verification is unavailable") from exc
    if membership.get("keycloak_id") != body.owner_user_id or membership.get("tenant_id") != tenant_id:
        raise HTTPException(404, "active tenant member not found")
    mailbox.owner_user_id = body.owner_user_id
    await s.commit()
    await s.refresh(mailbox)
    return {"id": mailbox.id, "address": mailbox.full_address, "owner_user_id": mailbox.owner_user_id}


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
