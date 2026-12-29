from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.core.security import current_user
from app.core.config import settings
from app.db.session import get_db
from app.services.model_router import run_inference
from app.services.billing_client import charge_inference

router = APIRouter(prefix="/api/v1/ai/corrections", tags=["ai-corrections"])


class CorrectionRequest(BaseModel):
    text: str
    instruction: str = "Correct errors while preserving meaning."
    model: str | None = None
    request_id: str | None = Field(default=None, min_length=8, max_length=128)
    max_tokens: int = Field(default=512, ge=1, le=32768)


@router.post("/propose")
async def propose(body: CorrectionRequest, user=Depends(current_user), db=Depends(get_db)):
    prompt = (
        "You are Shopnoltd's correction assistant. Return ONLY the corrected text, "
        "then a short 'CHANGES:' section describing what was corrected. Never invent facts.\n\n"
        f"Instruction: {body.instruction}\n\nTEXT:\n{body.text}"
    )
    if settings.ai_billing_enabled and not body.request_id:
        raise HTTPException(422, "request_id is required for safely metered AI corrections")
    result, resolved_model = await run_inference(
        db=db,
        prompt=prompt,
        model_name=body.model,
        attachments=[],
        max_tokens=body.max_tokens,
    )
    billing = await charge_inference(
        user,
        resolved_model.model_name,
        result.tokens_used,
        body.request_id,
        result.prompt_tokens,
        result.completion_tokens,
        free_tier=bool(resolved_model.capabilities and resolved_model.capabilities.get("free_tier")),
    )
    return {
        "mode": "propose",
        "corrected_text": result.text,
        "tokens": result.tokens_used,
        "billing": billing,
    }


@router.post("/fix")
async def fix(body: CorrectionRequest, user=Depends(current_user), db=Depends(get_db)):
    prompt = (
        "Act as a careful code/text fixer. Return a corrected version and a concise "
        "CHANGES section. Do not claim to have executed or verified anything.\n\n"
        f"Instruction: {body.instruction}\n\nINPUT:\n{body.text}"
    )
    if settings.ai_billing_enabled and not body.request_id:
        raise HTTPException(422, "request_id is required for safely metered AI corrections")
    result, resolved_model = await run_inference(
        db=db,
        prompt=prompt,
        model_name=body.model,
        attachments=[],
        max_tokens=body.max_tokens,
    )
    billing = await charge_inference(
        user,
        resolved_model.model_name,
        result.tokens_used,
        body.request_id,
        result.prompt_tokens,
        result.completion_tokens,
        free_tier=bool(resolved_model.capabilities and resolved_model.capabilities.get("free_tier")),
    )
    return {
        "mode": "fix",
        "proposal": result.text,
        "requires_approval": True,
        "tokens": result.tokens_used,
        "billing": billing,
    }
