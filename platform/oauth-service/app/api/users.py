import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import verify_token, verify_token_admin
from app.models.models import AccountProvisioningJob, UserMirror, UserProfile
from app.schemas.schemas import UserAdminPatch, UserIn, UserOut

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token_admin(creds.credentials)


ADMIN_URL = f"{settings.keycloak_url}/admin/realms/{settings.keycloak_realm}"


async def kc_token():
    async with httpx.AsyncClient() as c:
        r = await c.post(
            f"{settings.keycloak_url}/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": settings.keycloak_admin_user,
                "password": settings.keycloak_admin_password,
            },
        )
    r.raise_for_status()
    return r.json()["access_token"]


def _user_name(payload: dict) -> str:
    name = (payload.get("name") or "").strip()
    if name:
        return name
    given = (payload.get("given_name") or "").strip()
    family = (payload.get("family_name") or "").strip()
    return " ".join(part for part in (given, family) if part)


def _normalize_email(value: object) -> str:
    """Use one normalized email representation for every identity write path."""
    return str(value or "").strip().lower()


def _require_verified_legacy_email(payload: dict, legacy_email: str) -> None:
    """Only link an imported account when the signed Keycloak token proves email ownership."""
    if payload.get("email_verified") is not True:
        raise HTTPException(403, "verify your email before linking the legacy account")
    if _normalize_email(payload.get("email")) != _normalize_email(legacy_email):
        raise HTTPException(409, "verified email does not match the legacy account email")


async def _find_email_owner(
    s: AsyncSession, email: str, *, exclude_user_id: str | None = None
) -> UserMirror | None:
    """Find a case-insensitive email owner and fail closed on legacy duplicates."""
    stmt = select(UserMirror).where(func.lower(UserMirror.email) == email)
    if exclude_user_id:
        stmt = stmt.where(UserMirror.id != exclude_user_id)
    owners = (
        await s.execute(stmt.order_by(UserMirror.id).limit(2))
    ).scalars().all()
    if len(owners) > 1:
        raise HTTPException(
            409,
            "email matches multiple existing accounts; administrator reconciliation required",
        )
    return owners[0] if owners else None


def _with_tenant_attribute(user_representation: dict, tenant_id: str | None) -> dict:
    """Preserve Keycloak user attributes while synchronizing the signed tenant claim."""
    updated = dict(user_representation)
    attributes = dict(updated.get("attributes") or {})
    if tenant_id is None or not str(tenant_id).strip():
        attributes.pop("tenant_id", None)
    else:
        attributes["tenant_id"] = [str(tenant_id).strip()]
    updated["attributes"] = attributes
    return updated


async def _ensure_account_provisioning_jobs(s: AsyncSession, u: UserMirror) -> None:
    """Atomically enqueue domain and mailbox work; never claim provider success."""
    for resource_type in ("subdomain", "mailbox"):
        stmt = pg_insert(AccountProvisioningJob).values(
            user_id=u.id,
            keycloak_id=u.keycloak_id,
            resource_type=resource_type,
            status="pending",
            attempts=0,
        ).on_conflict_do_nothing(
            constraint="uq_account_provisioning_user_resource"
        )
        await s.execute(stmt)


def _user_out(u: UserMirror) -> UserOut:
    return UserOut(
        id=u.id,
        sub=u.keycloak_id,
        email=u.email,
        name=u.name or "",
        tenant_id=u.tenant_id,
        roles=u.roles or [],
        active=bool(u.active),
        identity_source=u.identity_source or "keycloak",
    )


async def ensure_user_mirror(payload: dict, s: AsyncSession) -> UserMirror:
    keycloak_id = payload.get("sub")
    email = _normalize_email(payload.get("email"))

    if not keycloak_id:
        raise HTTPException(401, "authenticated token is missing subject")
    if not email:
        raise HTTPException(400, "authenticated token is missing email")

    existing = (
        await s.execute(select(UserMirror).where(UserMirror.keycloak_id == keycloak_id))
    ).scalar_one_or_none()
    if existing:
        if existing.identity_source == "legacy_sql":
            _require_verified_legacy_email(payload, existing.email)
        # Keycloak is authoritative for identity roles. Refresh the mirror from
        # the already-validated token so first-login defaults cannot leave an
        # administrator mislabeled as a customer in the portal.
        token_roles = sorted(set(payload.get("roles") or []))
        if sorted(set(existing.roles or [])) != token_roles:
            existing.roles = token_roles

        # Only replace tenant scope when the signed token explicitly provides it.
        # Never infer or assign a tenant from client-supplied request data.
        token_tenant_id = payload.get("tenant_id")
        if token_tenant_id and existing.tenant_id != token_tenant_id:
            existing.tenant_id = token_tenant_id

        profile = (
            await s.execute(select(UserProfile).where(UserProfile.user_id == existing.id))
        ).scalar_one_or_none()
        if not profile:
            profile = UserProfile(
                user_id=existing.id,
                display_name=existing.name or email.split("@")[0],
                first_name=(payload.get("given_name") or "").strip() or None,
                last_name=(payload.get("family_name") or "").strip() or None,
                source="registration",
            )
            s.add(profile)
        await _ensure_account_provisioning_jobs(s, existing)
        await s.commit()
        return existing

    email_owner = await _find_email_owner(s, email)
    if email_owner and email_owner.keycloak_id != keycloak_id:
        # An imported legacy row may have a synthetic import:<id> subject.
        # Replace only that synthetic subject, and only after Keycloak has
        # cryptographically validated a token with email_verified=true.
        if (
            email_owner.identity_source == "legacy_sql"
            and email_owner.keycloak_id.startswith("import:")
        ):
            _require_verified_legacy_email(payload, email_owner.email)
            previous_subject = email_owner.keycloak_id
            email_owner.keycloak_id = keycloak_id
            email_owner.roles = sorted(set(payload.get("roles") or []))
            token_tenant_id = payload.get("tenant_id")
            if token_tenant_id:
                email_owner.tenant_id = token_tenant_id
            email_owner.active = True
            await s.execute(
                update(AccountProvisioningJob)
                .where(
                    AccountProvisioningJob.user_id == email_owner.id,
                    AccountProvisioningJob.keycloak_id == previous_subject,
                )
                .values(keycloak_id=keycloak_id)
            )
            profile = (
                await s.execute(
                    select(UserProfile).where(UserProfile.user_id == email_owner.id)
                )
            ).scalar_one_or_none()
            if not profile:
                profile = UserProfile(
                    user_id=email_owner.id,
                    display_name=email_owner.name or email.split("@")[0],
                    first_name=(payload.get("given_name") or "").strip() or None,
                    last_name=(payload.get("family_name") or "").strip() or None,
                    source="legacy_sql",
                )
                s.add(profile)
            await _ensure_account_provisioning_jobs(s, email_owner)
            await s.commit()
            await s.refresh(email_owner)
            return email_owner
        raise HTTPException(409, "email is already linked to another account")

    u = UserMirror(
        keycloak_id=keycloak_id,
        email=email,
        name=_user_name(payload),
        tenant_id=payload.get("tenant_id"),
        roles=payload.get("roles") or [],
        active=True,
        identity_source="keycloak",
    )
    s.add(u)

    try:
        await s.flush()
    except IntegrityError:
        await s.rollback()
        existing = (
            await s.execute(select(UserMirror).where(UserMirror.keycloak_id == keycloak_id))
        ).scalar_one_or_none()
        if existing:
            await _ensure_account_provisioning_jobs(s, existing)
            await s.commit()
            return existing
        email_owner = await _find_email_owner(s, email)
        if email_owner and email_owner.keycloak_id != keycloak_id:
            raise HTTPException(409, "email is already linked to another account")
        raise HTTPException(409, "unable to provision account safely")

    profile = (
        await s.execute(select(UserProfile).where(UserProfile.user_id == u.id))
    ).scalar_one_or_none()
    if not profile:
        profile = UserProfile(
            user_id=u.id,
            display_name=u.name or email.split("@")[0],
            first_name=(payload.get("given_name") or "").strip() or None,
            last_name=(payload.get("family_name") or "").strip() or None,
            source="registration",
        )
        s.add(profile)
    await _ensure_account_provisioning_jobs(s, u)
    await s.commit()
    await s.refresh(u)
    return u


@router.post("", response_model=UserOut, status_code=201)
async def create(body: UserIn, user=Depends(admin), s: AsyncSession = Depends(db)):
    email = _normalize_email(body.email)
    if not email:
        raise HTTPException(400, "email is required")
    if await _find_email_owner(s, email):
        raise HTTPException(409, "email is already linked to another account")

    tok = await kc_token()
    async with httpx.AsyncClient() as c:
        r = await c.post(
            f"{ADMIN_URL}/users",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "email": email,
                "username": email,
                "firstName": body.name,
                "enabled": True,
                "emailVerified": False,
                "credentials": [{"type": "password", "value": body.password, "temporary": False}]
                if body.password
                else [],
            },
        )
    if r.status_code == 409:
        raise HTTPException(409, "user already exists")
    r.raise_for_status()
    async with httpx.AsyncClient() as c:
        r2 = await c.get(
            f"{ADMIN_URL}/users?email={email}", headers={"Authorization": f"Bearer {tok}"}
        )
    kc_id = r2.json()[0]["id"]
    u = UserMirror(
        keycloak_id=kc_id,
        email=email,
        name=body.name,
        tenant_id=body.tenant_id,
        identity_source="keycloak",
    )
    s.add(u)
    await s.flush()
    s.add(UserProfile(user_id=u.id, display_name=body.name or email.split("@")[0], source="admin_created"))
    # Admin-created identities must receive the same durable provisioning jobs
    # as identities first mirrored during an authenticated user request.
    await _ensure_account_provisioning_jobs(s, u)
    await s.commit()
    await s.refresh(u)
    return _user_out(u)


@router.get("", response_model=list[UserOut])
async def list_(
    user=Depends(admin),
    s: AsyncSession = Depends(db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    q: str = Query("", max_length=200),
):
    stmt = select(UserMirror).order_by(UserMirror.created_at, UserMirror.id)
    search = q.strip()
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            func.lower(UserMirror.email).like(pattern)
            | func.lower(UserMirror.name).like(pattern)
            | func.lower(UserMirror.id).like(pattern)
            | func.lower(UserMirror.identity_source).like(pattern)
        )
    res = await s.execute(stmt.offset(offset).limit(limit))
    return [_user_out(u) for u in res.scalars().all()]


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(user_id: str, body: UserAdminPatch, user=Depends(admin), s: AsyncSession = Depends(db)):
    u = (await s.execute(select(UserMirror).where(UserMirror.id == user_id))).scalar_one_or_none()
    if not u:
        raise HTTPException(404, "user not found")

    changes = body.model_dump(exclude_unset=True)
    if "email" in changes:
        email = _normalize_email(changes["email"])
        if not email:
            raise HTTPException(400, "email cannot be empty")
        owner = await _find_email_owner(s, email, exclude_user_id=u.id)
        if owner:
            raise HTTPException(409, "email is already linked to another account")
        if u.keycloak_id.startswith("import:"):
            raise HTTPException(409, "legacy synthetic identity cannot change email through the admin API")
        tok = await kc_token()
        async with httpx.AsyncClient() as c:
            r = await c.put(
                f"{ADMIN_URL}/users/{u.keycloak_id}",
                headers={"Authorization": f"Bearer {tok}"},
                json={"email": email, "username": email},
            )
            r.raise_for_status()
        u.email = email

    if "name" in changes:
        u.name = (changes["name"] or "").strip()
        if not u.keycloak_id.startswith("import:"):
            tok = await kc_token()
            async with httpx.AsyncClient() as c:
                r = await c.put(
                    f"{ADMIN_URL}/users/{u.keycloak_id}",
                    headers={"Authorization": f"Bearer {tok}"},
                    json={"firstName": u.name},
                )
                r.raise_for_status()

    if "tenant_id" in changes:
        tenant_id = changes["tenant_id"]
        if u.keycloak_id.startswith("import:"):
            raise HTTPException(409, "legacy synthetic identity has no Keycloak tenant claim")
        tok = await kc_token()
        async with httpx.AsyncClient() as c:
            current = await c.get(
                f"{ADMIN_URL}/users/{u.keycloak_id}",
                headers={"Authorization": f"Bearer {tok}"},
            )
            current.raise_for_status()
            representation = _with_tenant_attribute(current.json(), tenant_id)
            updated = await c.put(
                f"{ADMIN_URL}/users/{u.keycloak_id}",
                headers={"Authorization": f"Bearer {tok}"},
                json=representation,
            )
            updated.raise_for_status()
        u.tenant_id = str(tenant_id).strip() if tenant_id is not None and str(tenant_id).strip() else None
    if "active" in changes and changes["active"] is not None:
        active = bool(changes["active"])
        if not u.keycloak_id.startswith("import:"):
            tok = await kc_token()
            async with httpx.AsyncClient() as c:
                r = await c.put(
                    f"{ADMIN_URL}/users/{u.keycloak_id}",
                    headers={"Authorization": f"Bearer {tok}"},
                    json={"enabled": active},
                )
                r.raise_for_status()
        u.active = active

    await s.commit()
    await s.refresh(u)
    return _user_out(u)


@router.post("/{user_id}/password-reset", response_model=dict)
async def password_reset(user_id: str, user=Depends(admin), s: AsyncSession = Depends(db)):
    u = (await s.execute(select(UserMirror).where(UserMirror.id == user_id))).scalar_one_or_none()
    if not u:
        raise HTTPException(404, "user not found")
    if u.keycloak_id.startswith("import:"):
        raise HTTPException(409, "legacy synthetic identity has no Keycloak recovery endpoint")
    tok = await kc_token()
    async with httpx.AsyncClient() as c:
        r = await c.put(
            f"{ADMIN_URL}/users/{u.keycloak_id}/execute-actions-email",
            params={"lifespan": "1800", "client_id": "shopnoltd-web"},
            headers={"Authorization": f"Bearer {tok}"},
            json=["UPDATE_PASSWORD"],
        )
        r.raise_for_status()
    return {"status": "sent", "user_id": u.id, "email": u.email}


@router.delete("/{user_id}", response_model=dict)
async def deactivate_user(user_id: str, user=Depends(admin), s: AsyncSession = Depends(db)):
    u = (await s.execute(select(UserMirror).where(UserMirror.id == user_id))).scalar_one_or_none()
    if not u:
        raise HTTPException(404, "user not found")
    if not u.keycloak_id.startswith("import:"):
        tok = await kc_token()
        async with httpx.AsyncClient() as c:
            r = await c.put(
                f"{ADMIN_URL}/users/{u.keycloak_id}",
                headers={"Authorization": f"Bearer {tok}"},
                json={"enabled": False},
            )
            r.raise_for_status()
    u.active = False
    await s.commit()
    return {"status": "deactivated", "user_id": u.id}


@router.get("/reconciliation", response_model=dict)
async def reconciliation_report(user=Depends(admin), s: AsyncSession = Depends(db)):
    """Read-only report for current vs previous-website identity provenance."""
    total = int((await s.execute(select(func.count()).select_from(UserMirror))).scalar_one())
    legacy = int(
        (
            await s.execute(
                select(func.count()).select_from(UserMirror).where(UserMirror.identity_source == "legacy_sql")
            )
        ).scalar_one()
    )
    current = total - legacy
    active = int(
        (await s.execute(select(func.count()).select_from(UserMirror).where(UserMirror.active.is_(True)))).scalar_one()
    )
    profiles = int((await s.execute(select(func.count()).select_from(UserProfile))).scalar_one())
    linked_profiles = int(
        (
            await s.execute(
                select(func.count()).select_from(UserProfile).join(UserMirror, UserProfile.user_id == UserMirror.id)
            )
        ).scalar_one()
    )
    orphan_profiles = profiles - linked_profiles
    legacy_profiles = int(
        (
            await s.execute(
                select(func.count())
                .select_from(UserProfile)
                .join(UserMirror, UserProfile.user_id == UserMirror.id)
                .where(UserMirror.identity_source == "legacy_sql")
            )
        ).scalar_one()
    )
    current_profiles = linked_profiles - legacy_profiles
    duplicate_emails = int(
        (
            await s.execute(
                select(func.count())
                .select_from(
                    select(func.lower(UserMirror.email))
                    .group_by(func.lower(UserMirror.email))
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        ).scalar_one()
    )
    duplicate_keycloak_ids = int(
        (
            await s.execute(
                select(func.count())
                .select_from(
                    select(UserMirror.keycloak_id).group_by(UserMirror.keycloak_id).having(func.count() > 1).subquery()
                )
            )
        ).scalar_one()
    )
    return {
        "status": "ok",
        "source_policy": {
            "current_canonical": "users records not marked legacy_sql",
            "previous_website": "users records marked legacy_sql",
            "reimport_policy": "idempotent_by_unique_email_and_keycloak_id",
            "destructive_actions": "none",
        },
        "users": {
            "total_canonical_records": total,
            "current": current,
            "previous_website_legacy": legacy,
            "active": active,
        },
        "profiles": {
            "total_rows": profiles,
            "linked_to_users": linked_profiles,
            "current_canonical": current_profiles,
            "previous_website_legacy": legacy_profiles,
            "orphan_rows": orphan_profiles,
        },
        "integrity": {
            "duplicate_emails": duplicate_emails,
            "duplicate_keycloak_ids": duplicate_keycloak_ids,
            "safe_for_reconciliation": duplicate_emails == 0 and duplicate_keycloak_ids == 0,
        },
    }


@router.post("/sync-keycloak", response_model=dict)
async def sync_keycloak(user=Depends(admin), s: AsyncSession = Depends(db)):
    """Reconcile enabled Keycloak identities without recreating legacy users."""
    tok = await kc_token()
    synced = 0
    created_users = 0
    created_profiles = 0
    skipped_conflicts = 0
    first = 0

    async with httpx.AsyncClient(timeout=30) as c:
        while True:
            r = await c.get(
                f"{ADMIN_URL}/users",
                params={"first": first, "max": 200, "briefRepresentation": "false"},
                headers={"Authorization": f"Bearer {tok}"},
            )
            r.raise_for_status()
            batch = r.json()
            if not batch:
                break

            for payload in batch:
                if not payload.get("enabled", True):
                    continue
                keycloak_id = payload.get("id")
                email = _normalize_email(payload.get("email"))
                if not keycloak_id or not email:
                    continue

                existing = (
                    await s.execute(select(UserMirror).where(UserMirror.keycloak_id == keycloak_id))
                ).scalar_one_or_none()

                if not existing:
                    email_owner = await _find_email_owner(s, email)
                    if email_owner and email_owner.keycloak_id != keycloak_id:
                        skipped_conflicts += 1
                        continue
                    existing = UserMirror(
                        keycloak_id=keycloak_id,
                        email=email,
                        name=_user_name(payload),
                        tenant_id=(payload.get("attributes") or {}).get("tenant_id", [None])[0],
                        roles=[],
                        active=True,
                        identity_source="keycloak",
                    )
                    s.add(existing)
                    await s.flush()
                    created_users += 1
                else:
                    # Legacy records remain sourced from the previous website.
                    if existing.identity_source != "legacy_sql":
                        email_owner = await _find_email_owner(
                            s, email, exclude_user_id=existing.id
                        )
                        if email_owner:
                            skipped_conflicts += 1
                            continue
                        existing.email = email
                        existing.name = _user_name(payload) or existing.name
                        attrs = payload.get("attributes") or {}
                        tenant_values = attrs.get("tenant_id") or []
                        if tenant_values:
                            existing.tenant_id = tenant_values[0]
                    existing.active = True

                profile = (
                    await s.execute(select(UserProfile).where(UserProfile.user_id == existing.id))
                ).scalar_one_or_none()
                if not profile:
                    profile = UserProfile(
                        user_id=existing.id,
                        display_name=existing.name or email.split("@")[0],
                        first_name=(payload.get("firstName") or payload.get("givenName") or "").strip() or None,
                        last_name=(payload.get("lastName") or payload.get("familyName") or "").strip() or None,
                        source="legacy_sql" if existing.identity_source == "legacy_sql" else "keycloak_sync",
                    )
                    s.add(profile)
                    created_profiles += 1
                synced += 1

            await s.commit()
            if len(batch) < 200:
                break
            first += len(batch)

    return {
        "status": "completed",
        "keycloak_users_synced": synced,
        "users_created": created_users,
        "profiles_created": created_profiles,
        "conflicts_skipped": skipped_conflicts,
        "legacy_records_recreated": 0,
    }


@router.get("/me")
async def me(creds: HTTPAuthorizationCredentials = Depends(bearer), s: AsyncSession = Depends(db)):
    payload = await verify_token(creds.credentials)
    u = await ensure_user_mirror(payload, s)
    return _user_out(u)

@router.get("/me/provisioning", response_model=dict)
async def my_provisioning_status(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    s: AsyncSession = Depends(db),
):
    """Return only the authenticated user's provisioning state, never provider secrets."""
    try:
        payload = await verify_token(creds.credentials)
    except (ValueError, PermissionError) as exc:
        # Authentication failures are client errors, not unhandled 500s. Keep
        # verifier details (which may contain token/header data) out of responses.
        raise HTTPException(401, "invalid or expired authentication token") from exc
    except httpx.HTTPError as exc:
        # A JWKS/identity-provider outage is not evidence that the user's token
        # is invalid. Return a generic temporary failure without leaking details.
        raise HTTPException(503, "authentication service temporarily unavailable") from exc

    keycloak_id = payload.get("sub")
    if not keycloak_id:
        raise HTTPException(401, "authenticated token is missing subject")

    jobs = (
        await s.execute(
            select(AccountProvisioningJob)
            .where(AccountProvisioningJob.keycloak_id == keycloak_id)
            .order_by(AccountProvisioningJob.created_at.asc(), AccountProvisioningJob.resource_type.asc())
        )
    ).scalars().all()

    return {
        "status": "ok",
        "provisioning": [
            {
                "resource_type": job.resource_type,
                "status": job.status,
                "attempts": job.attempts,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "updated_at": job.updated_at.isoformat() if job.updated_at else None,
                # Never return raw exception/provider text, which can contain internal details.
                "message": (
                    "Provisioning failed; contact support."
                    if job.status == "failed"
                    else (
                        "Mailbox setup is pending until a supported hosted-mail provider and verified owner activation are configured."
                        if job.resource_type == "mailbox" and job.status in ("pending", "processing")
                        else (
                            "Your included free domain is awaiting provider confirmation; it will show as active only after provisioning is verified."
                            if job.resource_type == "subdomain" and job.status in ("pending", "processing")
                            else None
                        )
                    )
                ),
                "entitlement_status": (
                    "provisioned"
                    if job.status == "active"
                    else (
                        "setup_failed"
                        if job.resource_type == "mailbox" and job.status == "failed"
                        else (
                            "included_pending_setup"
                            if job.resource_type == "mailbox"
                            else "pending"
                        )
                    )
                ),
            }
            for job in jobs
        ],
    }

