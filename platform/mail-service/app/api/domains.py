from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.security import verify_token_admin
from app.models.models import Domain
from app.schemas.schemas import DomainIn

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token_admin(creds.credentials)


@router.post("", status_code=201)
async def add(body: DomainIn, user=Depends(admin), s: AsyncSession = Depends(db)):
    """Fail closed until DNS ownership and DMS domain authorization are implemented.

    The former implementation provisioned Mailcow directly, bypassing the
    configured DMS provider and any future domain ownership checks. Do not
    create a database or provider domain from this legacy endpoint.
    """
    raise HTTPException(
        503,
        "mail domain registration is temporarily unavailable until DNS ownership verification is enabled",
    )


@router.get("")
async def list_(user=Depends(admin), s: AsyncSession = Depends(db)):
    """List only domains visible to the authenticated administrator's tenant."""
    tenant_id = str(user.get("tenant_id") or "").strip()
    if not tenant_id:
        raise HTTPException(401, "authenticated tenant identity is required")
    res = await s.execute(select(Domain).where(Domain.tenant_id == tenant_id))
    return [{"id": d.id, "name": d.name, "active": d.active} for d in res.scalars().all()]
