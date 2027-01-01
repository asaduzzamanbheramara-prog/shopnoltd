import secrets
import uuid
from html import escape
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.config import settings
from app.core.mailcow import call_mailcow
from app.providers.domain_authorization import issue_domain_authorization
from app.providers.dms import (
    DMSProvisioningError,
    change_mailbox_password as change_dms_mailbox_password,
    create_mailbox as create_dms_mailbox,
)
from app.providers.membership import lookup_active_membership
from app.core.security import oauth2_scheme, verify_token, verify_token_admin
from app.core.mailbox_action_tokens import (
    issue_mailbox_action_token, consume_mailbox_action_token,
    claim_mailbox_action_token, complete_mailbox_action_token,
)
from app.providers.smtp import SMTPDeliveryError, send_transactional_email
from app.models.models import Domain, Mailbox
from app.schemas.schemas import (
    MailboxIn, MailboxOwnerIn, MailboxPasswordChangeIn, MailboxActionCompleteIn,
)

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
    if getattr(d, "verification_status", "legacy_unverified") != "verified" or not getattr(d, "verified_at", None):
        raise HTTPException(409, "domain ownership must be DNS-verified before mailbox provisioning")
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
            owner_scope = str(d.owner_user_id or user.get("sub") or "").strip()
            if not owner_scope:
                raise DMSProvisioningError("verified domain owner identity is unavailable")
            domain_authorization = issue_domain_authorization(d.name, tenant_id, owner_scope, mailbox.id, "create")
            await create_dms_mailbox(full, password, body.quota_mb, mailbox.id, domain_authorization)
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


def _verified_email(user: dict) -> str:
    # OIDC email_verified is a boolean claim. Fail closed on missing/string values.
    email = user.get("email")
    if user.get("email_verified") is not True or not isinstance(email, str):
        raise HTTPException(403, "a verified Keycloak email address is required")
    email = email.strip().lower()
    if len(email) > 254 or "@" not in email or any(ord(ch) < 33 or ord(ch) == 127 for ch in email):
        raise HTTPException(403, "a verified Keycloak email address is required")
    return email


def _mail_action_base_url() -> str:
    value = settings.mail_frontend_base_url.strip().rstrip("/")
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower()
        allowed_host = host == "shopnoltd.dpdns.org" or host.endswith(".shopnoltd.dpdns.org")
        if (
            parsed.scheme != "https" or not allowed_host
            or parsed.username is not None or parsed.password is not None
            or parsed.port not in (None, 443) or parsed.query or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("invalid action link origin")
    except ValueError as exc:
        raise HTTPException(503, "mail action links are not configured") from exc
    if not value:
        raise HTTPException(503, "mail action links are not configured")
    return value


async def _request_mailbox_action(mailbox_id: str, purpose: str, user: dict, s: AsyncSession):
    user_id = str(user.get("sub", "")).strip()
    tenant_id = _tenant_id(user)
    email = _verified_email(user)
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

    # Keep the response identical for missing or wrong-state mailboxes so this
    # endpoint does not become a mailbox-existence oracle.
    if mailbox is None:
        return {"accepted": True, "message": "If the mailbox is eligible, an email will be sent."}
    if purpose == "activation" and (mailbox.active or mailbox.provisioning_status != "activation_pending"):
        return {"accepted": True, "message": "If the mailbox is eligible, an email will be sent."}
    if purpose == "password_reset" and (not mailbox.active or mailbox.provisioning_status != "active"):
        return {"accepted": True, "message": "If the mailbox is eligible, an email will be sent."}

    base_url = _mail_action_base_url()
    try:
        _record, raw_token = await issue_mailbox_action_token(
            s,
            mailbox_id=mailbox.id,
            user_id=user_id,
            email=email,
            purpose=purpose,
        )
    except RuntimeError:
        return {"accepted": True, "message": "If the mailbox is eligible, an email will be sent."}
    await s.commit()

    action_path = "activate" if purpose == "activation" else "reset-password"
    action_url = f"{base_url}/mail/{action_path}?token={quote(raw_token, safe='')}"
    safe_url = escape(action_url, quote=True)
    label = "activate your mailbox" if purpose == "activation" else "reset your mailbox password"
    subject = "Activate your Shopnoltd mailbox" if purpose == "activation" else "Reset your Shopnoltd mailbox password"
    text_body = (
        f"Use this secure link to {label}:\n{action_url}\n\n"
        "This link expires in 30 minutes and can be used once. "
        "If you did not request this, ignore this email."
    )
    html_body = (
        f"<p>Use this secure link to {escape(label)}:</p>"
        f'<p><a href="{safe_url}">Continue</a></p>'
        "<p>This link expires in 30 minutes and can be used once. "
        "If you did not request this, ignore this email.</p>"
    )
    try:
        await send_transactional_email(email, subject, text_body, html_body)
    except SMTPDeliveryError as exc:
        # Revoke the token if delivery was not confirmed; a subsequent request
        # can safely issue a fresh token. Never expose provider details.
        await consume_mailbox_action_token(s, raw_token=raw_token, purpose=purpose)
        await s.commit()
        raise HTTPException(503, "transactional email delivery is unavailable") from None
    return {"accepted": True, "message": "If the mailbox is eligible, an email will be sent."}


@router.post("/mine/{mailbox_id}/activation-request", status_code=202)
async def request_mailbox_activation(
    mailbox_id: str,
    user=Depends(current_user),
    s: AsyncSession = Depends(db),
):
    """Email a one-time activation link to the authenticated owner's verified address."""
    return await _request_mailbox_action(mailbox_id, "activation", user, s)


@router.post("/mine/{mailbox_id}/password-reset-request", status_code=202)
async def request_mailbox_password_reset(
    mailbox_id: str,
    user=Depends(current_user),
    s: AsyncSession = Depends(db),
):
    """Email a one-time password-reset link to the authenticated owner's verified address."""
    return await _request_mailbox_action(mailbox_id, "password_reset", user, s)




async def _complete_mailbox_action(purpose: str, body: MailboxActionCompleteIn, s: AsyncSession):
    """Apply the DMS password change before atomically finalizing token/mailbox state.

    A claimed token retains its operation ID for retries. If the provider succeeds
    but the database commit is lost, resubmitting the same token and password
    replays the same DMS operation rather than performing a second rotation.
    """
    try:
        claim = await claim_mailbox_action_token(s, raw_token=body.token, purpose=purpose)
    except ValueError:
        claim = None
    if claim is None:
        raise HTTPException(400, "mail action link is invalid, expired, or already used")

    mailbox = (
        await s.execute(
            select(Mailbox).where(
                Mailbox.id == claim["mailbox_id"],
                Mailbox.owner_user_id == claim["user_id"],
            )
        )
    ).scalar_one_or_none()
    if mailbox is None:
        await complete_mailbox_action_token(
            s, token_id=claim["id"], operation_id=claim["operation_id"]
        )
        await s.commit()
        raise HTTPException(400, "mail action link is invalid, expired, or already used")

    expected_state = (
        (not mailbox.active and mailbox.provisioning_status == "activation_pending")
        if purpose == "activation"
        else (mailbox.active and mailbox.provisioning_status == "active")
    )
    if not expected_state:
        await complete_mailbox_action_token(
            s, token_id=claim["id"], operation_id=claim["operation_id"]
        )
        await s.commit()
        raise HTTPException(400, "mail action link is invalid, expired, or already used")

    if settings.mail_provider.strip().lower() != "dms":
        await s.rollback()
        raise HTTPException(503, "mailbox password actions are not configured")
    domain = (
        await s.execute(
            select(Domain).where(
                Domain.id == mailbox.domain_id,
                Domain.tenant_id == mailbox.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if domain is None or domain.verification_status != "verified" or not domain.verified_at:
        await s.rollback()
        raise HTTPException(409, "verified domain ownership is required for mailbox password actions")
    try:
        domain_authorization = issue_domain_authorization(
            domain.name, mailbox.tenant_id, mailbox.owner_user_id,
            claim["operation_id"], "password_change",
        )
    except (RuntimeError, ValueError):
        await s.rollback()
        raise HTTPException(503, "verified-domain authorization is not configured") from None

    # Persist the claim/lease before the network call. A retry after the lease
    # expires uses the exact same operation ID and must submit the same password.
    await s.commit()
    try:
        await change_dms_mailbox_password(
            mailbox.full_address, body.password, claim["operation_id"], domain_authorization
        )
    except DMSProvisioningError:
        raise HTTPException(
            503,
            "mailbox password update is unconfirmed; retry this link with the same password after two minutes",
        ) from None
    except Exception:
        raise HTTPException(
            503,
            "mailbox password update is unconfirmed; retry this link with the same password after two minutes",
        ) from None

    finalized = await complete_mailbox_action_token(
        s, token_id=claim["id"], operation_id=claim["operation_id"]
    )
    if not finalized:
        await s.rollback()
        raise HTTPException(503, "mailbox state finalization is pending; retry this link with the same password")
    if purpose == "activation":
        mailbox.active = True
        mailbox.provisioning_status = "active"
    try:
        await s.commit()
    except Exception:
        await s.rollback()
        raise HTTPException(503, "mailbox state finalization is pending; retry this link with the same password") from None

    return {
        "status": "activated" if purpose == "activation" else "password_updated",
        "address": mailbox.full_address,
    }


@router.post("/actions/activate")
async def complete_mailbox_activation(
    body: MailboxActionCompleteIn,
    s: AsyncSession = Depends(db),
):
    """Complete mailbox activation using the emailed one-time token."""
    return await _complete_mailbox_action("activation", body, s)


@router.post("/actions/reset-password")
async def complete_mailbox_password_reset(
    body: MailboxActionCompleteIn,
    s: AsyncSession = Depends(db),
):
    """Complete a mailbox password reset using the emailed one-time token."""
    return await _complete_mailbox_action("password_reset", body, s)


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
    domain = (
        await s.execute(
            select(Domain).where(
                Domain.id == mailbox.domain_id,
                Domain.tenant_id == mailbox.tenant_id,
            )
        )
    ).scalar_one_or_none()
    if domain is None or domain.verification_status != "verified" or not domain.verified_at:
        raise HTTPException(409, "verified domain ownership is required for mailbox password changes")

    operation_id = str(uuid.uuid4())
    try:
        domain_authorization = issue_domain_authorization(
            domain.name, tenant_id, user_id, operation_id, "password_change"
        )
        result = await change_dms_mailbox_password(
            mailbox.full_address, body.password, operation_id, domain_authorization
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
