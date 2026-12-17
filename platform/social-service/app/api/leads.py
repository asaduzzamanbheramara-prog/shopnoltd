from __future__ import annotations

import ipaddress
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.security import verify_token

router = APIRouter()
bearer = HTTPBearer()

STATUSES = {"new", "reviewed", "contacted", "replied", "qualified", "quoted", "won", "lost"}


async def db():
    async with SessionLocal() as session:
        yield session


async def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        user = await verify_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid authentication token") from exc
    _require_lead_manager(user)
    return user


def _require_lead_manager(user: dict) -> None:
    """Enforce the same canonical realm roles as the protected CRM page."""
    realm_roles = set(user.get("roles") or [])
    realm_roles.update(user.get("realm_roles") or [])
    realm_roles.update((user.get("realm_access") or {}).get("roles") or [])
    if not realm_roles.intersection({"platform_admin", "tenant_owner"}):
        raise HTTPException(status_code=403, detail="Administrator or tenant owner role required")


def _owner(user: dict) -> tuple[str, str]:
    tenant = str(user.get("tenant_id") or "default")
    owner = str(user.get("sub") or user.get("user_id") or "")
    if not owner:
        raise HTTPException(status_code=401, detail="Authenticated user identity is missing")
    return tenant, owner


def validate_source_url(value: str) -> str:
    raw = value.strip()
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("source_url must be an absolute HTTP(S) URL")
    if parsed.username or parsed.password:
        raise ValueError("source_url must not contain embedded credentials")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("source_url must reference a public host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("source_url must reference a public host")
    return raw


class LeadCreate(BaseModel):
    lead_name: str = Field(min_length=1, max_length=200)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=64)
    service_category: Literal["interior_design", "data_management", "software_services", "other"]
    source_url: str | None = Field(default=None, max_length=2048)
    source_platform: str | None = Field(default=None, max_length=40)
    evidence_summary: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    source_attestation: bool
    contact_permission: bool = False

    @field_validator("lead_name")
    @classmethod
    def require_lead_name(cls, value):
        normalized = value.strip()
        if not normalized:
            raise ValueError("lead_name must not be blank")
        return normalized

    @field_validator("source_platform", "evidence_summary", "notes")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("source_url")
    @classmethod
    def validate_url(cls, value):
        return validate_source_url(value) if value else value

    @field_validator("source_attestation")
    @classmethod
    def require_source_attestation(cls, value):
        if not value:
            raise ValueError("confirm that the source is public or was submitted with permission")
        return value

    @field_validator("contact_email")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if value else value


class LeadPatch(BaseModel):
    status: Literal["new", "reviewed", "contacted", "replied", "qualified", "quoted", "won", "lost"] | None = None
    notes: str | None = Field(default=None, max_length=4000)
    contact_permission: bool | None = None

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value):
        return value.strip() if value else value


@router.get("/leads")
async def list_leads(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    user=Depends(current_user),
    session: AsyncSession = Depends(db),
):
    if status and status not in STATUSES:
        raise HTTPException(422, "unsupported lead status")
    tenant, owner = _owner(user)
    rows = (await session.execute(text("""
        SELECT id, lead_name, contact_email, contact_phone, service_category,
               source_url, source_platform, evidence_summary, notes, status,
               contact_permission, created_at, updated_at
        FROM omnichannel_leads
        WHERE tenant_id=:tenant AND owner_user_id=:owner
          AND (:status IS NULL OR status=:status)
        ORDER BY created_at DESC LIMIT :limit
    """), {"tenant": tenant, "owner": owner, "status": status, "limit": limit})).mappings().all()
    return [dict(row) for row in rows]


@router.post("/leads", status_code=201)
async def create_lead(
    body: LeadCreate,
    user=Depends(current_user),
    session: AsyncSession = Depends(db),
):
    tenant, owner = _owner(user)
    lead_id = str(uuid4())
    row = (await session.execute(text("""
        INSERT INTO omnichannel_leads
          (id, tenant_id, owner_user_id, lead_name, contact_email, contact_phone,
           service_category, source_url, source_platform, evidence_summary, notes,
           source_attested, contact_permission, status)
        VALUES
          (:id, :tenant, :owner, :name, :email, :phone, :category, :source_url,
           :source_platform, :evidence, :notes, TRUE, :contact_permission, 'new')
        RETURNING id, lead_name, contact_email, contact_phone, service_category,
                  source_url, source_platform, evidence_summary, notes, status,
                  contact_permission, created_at, updated_at
    """), {
        "id": lead_id, "tenant": tenant, "owner": owner,
        "name": body.lead_name, "email": body.contact_email, "phone": body.contact_phone,
        "category": body.service_category, "source_url": body.source_url,
        "source_platform": body.source_platform, "evidence": body.evidence_summary,
        "notes": body.notes, "contact_permission": body.contact_permission,
    })).mappings().one()
    await session.commit()
    return dict(row)


@router.patch("/leads/{lead_id}")
async def update_lead(
    lead_id: str,
    body: LeadPatch,
    user=Depends(current_user),
    session: AsyncSession = Depends(db),
):
    tenant, owner = _owner(user)
    values = body.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "at least one field is required")
    row = (await session.execute(text("""
        UPDATE omnichannel_leads
        SET status=COALESCE(:status, status),
            notes=CASE WHEN :notes_set THEN :notes ELSE notes END,
            contact_permission=COALESCE(:contact_permission, contact_permission),
            updated_at=NOW()
        WHERE id=:id AND tenant_id=:tenant AND owner_user_id=:owner
        RETURNING id, lead_name, contact_email, contact_phone, service_category,
                  source_url, source_platform, evidence_summary, notes, status,
                  contact_permission, created_at, updated_at
    """), {
        "id": lead_id, "tenant": tenant, "owner": owner,
        "status": values.get("status"), "notes_set": "notes" in values,
        "notes": values.get("notes"), "contact_permission": values.get("contact_permission"),
    })).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "lead not found")
    await session.commit()
    return dict(row)
