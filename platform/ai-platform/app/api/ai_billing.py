from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import current_user, require_admin
from app.db.models import AIModel, AIModelPricing, AIUsageEvent
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/billing", tags=["ai-billing"])


class PricingUpdate(BaseModel):
    input_rate_microusd_per_million: int = Field(ge=0, le=1000000000000)
    output_rate_microusd_per_million: int = Field(ge=0, le=1000000000000)
    provider_input_rate_microusd_per_million: int = Field(default=0, ge=0, le=1000000000000)
    provider_output_rate_microusd_per_million: int = Field(default=0, ge=0, le=1000000000000)
    is_free: bool = False
    is_active: bool = True
    max_input_tokens: int = Field(default=32768, ge=1, le=1000000)
    max_output_tokens: int = Field(default=4096, ge=1, le=200000)


@router.get("/pricing")
async def list_pricing(_user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AIModel, AIModelPricing).outerjoin(
        AIModelPricing, AIModelPricing.model_id == AIModel.id
    ).order_by(AIModel.display_name.asc()))
    return [{
        "model_id": str(model.id),
        "model_name": model.model_name,
        "display_name": model.display_name,
        "pricing_configured": pricing is not None,
        "is_free": bool(pricing.is_free) if pricing else False,
        "is_active": bool(pricing.is_active) if pricing else False,
        "input_rate_microusd_per_million": pricing.input_rate_microusd_per_million if pricing else None,
        "output_rate_microusd_per_million": pricing.output_rate_microusd_per_million if pricing else None,
        "provider_input_rate_microusd_per_million": pricing.provider_input_rate_microusd_per_million if pricing else None,
        "provider_output_rate_microusd_per_million": pricing.provider_output_rate_microusd_per_million if pricing else None,
        "max_input_tokens": pricing.max_input_tokens if pricing else None,
        "max_output_tokens": pricing.max_output_tokens if pricing else None,
        "currency": "USD",
    } for model, pricing in result.all()]


@router.put("/pricing/{model_id}", dependencies=[Depends(require_admin)])
async def update_pricing(model_id: UUID, body: PricingUpdate, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    model = await db.get(AIModel, model_id)
    if not model:
        raise HTTPException(404, "AI model not found")
    if body.is_free and (body.input_rate_microusd_per_million != 0 or body.output_rate_microusd_per_million != 0):
        raise HTTPException(422, "Free models must have zero input and output rates")
    if not body.is_free and body.is_active and body.input_rate_microusd_per_million == 0 and body.output_rate_microusd_per_million == 0:
        raise HTTPException(422, "Paid models require a positive input or output rate")
    pricing = await db.scalar(select(AIModelPricing).where(AIModelPricing.model_id == model_id))
    if pricing is None:
        pricing = AIModelPricing(model_id=model_id)
        db.add(pricing)
    pricing.input_rate_microusd_per_million = body.input_rate_microusd_per_million
    pricing.output_rate_microusd_per_million = body.output_rate_microusd_per_million
    pricing.provider_input_rate_microusd_per_million = body.provider_input_rate_microusd_per_million
    pricing.provider_output_rate_microusd_per_million = body.provider_output_rate_microusd_per_million
    pricing.is_free = body.is_free
    pricing.is_active = body.is_active
    pricing.max_input_tokens = body.max_input_tokens
    pricing.max_output_tokens = body.max_output_tokens
    pricing.updated_by = str(user.get("sub") or "admin")
    await db.commit()
    return {"model_id": str(model_id), "pricing_configured": True, "is_free": pricing.is_free,
            "is_active": pricing.is_active, "input_rate_microusd_per_million": pricing.input_rate_microusd_per_million,
            "output_rate_microusd_per_million": pricing.output_rate_microusd_per_million, "provider_input_rate_microusd_per_million": pricing.provider_input_rate_microusd_per_million, "provider_output_rate_microusd_per_million": pricing.provider_output_rate_microusd_per_million, "currency": "USD"}


@router.get("/usage")
async def list_usage(user=Depends(current_user), db: AsyncSession = Depends(get_db), limit: int = 50):
    bounded = min(max(limit, 1), 200)
    result = await db.execute(select(AIUsageEvent).where(
        AIUsageEvent.user_id == str(user.get("sub") or "")
    ).order_by(desc(AIUsageEvent.created_at)).limit(bounded))
    return [{
        "request_id": row.request_id,
        "model_name": row.model_name,
        "provider_name": row.provider_name,
        "input_tokens": row.input_tokens,
        "output_tokens": row.output_tokens,
        "charged_amount": str(row.charged_amount),
        "currency": row.currency,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in result.scalars().all()]


@router.get("/admin/usage", dependencies=[Depends(require_admin)])
async def list_all_usage(_admin=Depends(current_user), db: AsyncSession = Depends(get_db), limit: int = 100):
    bounded = min(max(limit, 1), 500)
    result = await db.execute(select(AIUsageEvent).order_by(desc(AIUsageEvent.created_at)).limit(bounded))
    return [{
        "user_id": row.user_id,
        "request_id": row.request_id,
        "model_name": row.model_name,
        "provider_name": row.provider_name,
        "input_tokens": row.input_tokens,
        "output_tokens": row.output_tokens,
        "provider_cost_amount": str(row.provider_cost_amount) if row.provider_cost_amount is not None else None,
        "charged_amount": str(row.charged_amount),
        "currency": row.currency,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in result.scalars().all()]
