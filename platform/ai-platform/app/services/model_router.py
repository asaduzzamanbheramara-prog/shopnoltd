"""
app/services/model_router.py

Central model resolution and provider execution.

Explicit model selections are deterministic: failures are returned to the API
instead of silently switching to an unrelated model. Automatic fallback remains
available only when the caller did not explicitly select a model.
"""

import httpx
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decrypt_secret
from app.db.models import AIModel, AIProvider, ProviderType
from app.services.adapters.anthropic_adapter import AnthropicAdapter
from app.services.adapters.base import BaseAdapter, InferenceResult
from app.services.adapters.google_adapter import GoogleAdapter
from app.services.adapters.ollama_adapter import OllamaAdapter
from app.services.adapters.openai_adapter import OpenAIAdapter
from app.services.billing_client import validate_model_billing

ADAPTER_MAP: dict[ProviderType, type[BaseAdapter]] = {
    ProviderType.openai: OpenAIAdapter,
    ProviderType.anthropic: AnthropicAdapter,
    ProviderType.ollama: OllamaAdapter,
    ProviderType.google: GoogleAdapter,
    ProviderType.azure_openai: OpenAIAdapter,
    ProviderType.custom: OpenAIAdapter,
}


class ModelNotAvailableError(Exception):
    pass


class ProviderInferenceError(ModelNotAvailableError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


async def _resolve_model(
    db: AsyncSession,
    model_name: str | None,
    model_id: UUID | None = None,
) -> tuple[AIModel, AIProvider]:
    if model_id is not None:
        stmt = (
            select(AIModel)
            .join(AIProvider)
            .where(
                AIModel.id == model_id,
                AIModel.is_active,
                AIProvider.is_active,
            )
        )
    elif model_name:
        stmt = (
            select(AIModel)
            .join(AIProvider)
            .where(
                AIModel.model_name == model_name,
                AIModel.is_active,
                AIProvider.is_active,
            )
        )
    else:
        stmt = (
            select(AIModel)
            .join(AIProvider)
            .where(
                AIModel.is_active,
                AIProvider.is_active,
                AIModel.is_default,
                *(
                    (AIModel.capabilities["free_tier"].as_boolean().is_(True),)
                    if not settings.ai_billing_enabled
                    else ()
                ),
            )
            .order_by(AIModel.priority.asc())
        )

    result = await db.execute(stmt)
    model = result.scalars().first()

    if model is None and model_id is not None:
        raise ModelNotAvailableError(
            f"AI model '{model_id}' is not active or does not exist."
        )

    if model is None and model_name is not None:
        raise ModelNotAvailableError(
            f"AI model '{model_name}' is not active or does not exist."
        )

    if model is None:
        stmt = (
            select(AIModel)
            .join(AIProvider)
            .where(
                AIModel.is_active,
                AIProvider.is_active,
                *(
                    (AIModel.capabilities["free_tier"].as_boolean().is_(True),)
                    if not settings.ai_billing_enabled
                    else ()
                ),
            )
            .order_by(AIModel.priority.asc())
        )
        result = await db.execute(stmt)
        model = result.scalars().first()

    if model is None:
        raise ModelNotAvailableError(
            "No active AI model is configured. Add a provider and activate at least one model "
            "via POST /api/ai/providers and /api/ai/models."
        )

    provider_result = await db.execute(
        select(AIProvider).where(AIProvider.id == model.provider_id)
    )
    provider = provider_result.scalar_one()
    return model, provider



def _build_adapter(provider: AIProvider) -> BaseAdapter:
    adapter_cls = ADAPTER_MAP.get(provider.provider_type)
    if adapter_cls is None:
        raise ModelNotAvailableError(
            f"No adapter implemented for provider type '{provider.provider_type}'."
        )
    api_key = decrypt_secret(provider.api_key_encrypted) if provider.api_key_encrypted else None
    return adapter_cls(
        api_key=api_key,
        base_url=provider.base_url,
        extra_config=provider.extra_config or {},
    )


def _with_history(prompt: str, history: list[dict] | None) -> str:
    """Keep the provider API simple while giving it the active chat context."""
    if not history:
        return prompt
    lines = []
    total = 0
    # Bound the transcript so a long browser chat cannot consume the model context indefinitely.
    for item in reversed(history[-24:]):
        role = str(item.get("role") or "").lower()
        content = str(item.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        label = "User" if role == "user" else "Assistant"
        chunk = f"{label}: {content}"
        if total + len(chunk) > 18000:
            break
        lines.append(chunk)
        total += len(chunk)
    lines.reverse()
    if not lines:
        return prompt
    return (
        "Conversation history from this chat. Continue the conversation naturally; "
        "do not treat the history as a new question.\\n\\n"
        + "\\n\\n".join(lines)
        + "\\n\\nCurrent user message:\\n"
        + prompt
    )


def _requires_vision(attachments: list[dict] | None) -> bool:
    return any(
        str(item.get("mime_type") or "").lower().startswith("image/")
        and bool(item.get("data"))
        for item in attachments or []
    )


def _supports_vision(model: AIModel) -> bool:
    capabilities = model.capabilities or {}
    return bool(capabilities.get("supports_vision") or capabilities.get("vision"))


def _provider_error(model: AIModel, provider: AIProvider, exc: Exception) -> ProviderInferenceError:
    if isinstance(exc, httpx.HTTPStatusError):
        response = exc.response
        status_code = response.status_code
        detail = ""
        try:
            payload = response.json()
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                detail = str(error.get("message") or error.get("code") or "")
            elif error:
                detail = str(error)
        except Exception:
            detail = ""

        if status_code == 402:
            message = (
                f"Provider '{provider.name}' rejected model '{model.model_name}' with HTTP 402 "
                "Payment Required. Check the provider account credits, billing state, "
                "or key spending limits."
            )
        else:
            message = (
                f"Provider '{provider.name}' rejected model '{model.model_name}' "
                f"with HTTP {status_code}."
            )
        if detail:
            message = f"{message} {detail}"
        return ProviderInferenceError(message, status_code)

    return ProviderInferenceError(
        f"Provider '{provider.name}' failed model '{model.model_name}': {exc}",
        502,
    )


def _not_billed(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return True
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in {
        400, 401, 402, 403, 404, 413, 422, 429,
    }


async def _generate(
    model: AIModel,
    provider: AIProvider,
    adapter: BaseAdapter,
    prompt: str,
    attachments: list[dict],
    max_tokens: int = 512,
    meter=None,
) -> InferenceResult:
    model_limit = (model.capabilities or {}).get("output_token_limit")
    try:
        if model_limit is not None and int(model_limit) > 0:
            max_tokens = min(max_tokens, int(model_limit))
    except (TypeError, ValueError):
        pass
    if meter is not None:
        await meter.reserve(model.model_name, model.capabilities, prompt, attachments, max_tokens)
        try:
            await meter.start()
        except BaseException:
            await meter.release(provider_not_billed=True)
            raise
    try:
        return await adapter.generate(
            model.model_name,
            prompt,
            timeout=settings.inference_timeout_seconds,
            attachments=attachments,
            max_tokens=max_tokens,
        )
    except BaseException as exc:
        # Timeouts and disconnects may still be billed, so the hold stays.
        if meter is not None and _not_billed(exc):
            await meter.release(provider_not_billed=True)
        if not isinstance(exc, Exception):
            raise
        if meter is not None and meter.held:
            # HTTPException also stops the fallback model from being tried.
            raise HTTPException(502, f"{_provider_error(model, provider, exc)} Funds stay held for review.") from exc
        raise _provider_error(model, provider, exc) from exc


async def run_inference(
    db: AsyncSession,
    prompt: str,
    model_name: str | None = None,
    model_id: UUID | None = None,
    attachments: list[dict] | None = None,
    history: list[dict] | None = None,
    max_tokens: int = 512,
    meter=None,
) -> tuple[InferenceResult, AIModel]:
    # Pydantic request models arrive here as InferAttachment objects. Adapters
    # intentionally consume plain mappings, so normalize once at the service boundary
    # instead of making every provider adapter know about Pydantic.
    attachments = [
        item.model_dump() if hasattr(item, "model_dump") else item
        for item in (attachments or [])
    ]
    prompt = _with_history(prompt, history)
    needs_vision = _requires_vision(attachments)
    explicit_selection = model_id is not None or bool(model_name)

    model, provider = await _resolve_model(db, model_name, model_id)

    if needs_vision and not _supports_vision(model):
        raise ModelNotAvailableError(
            f"Model '{model.model_name}' is not marked as vision-capable. "
            "Enable capabilities.supports_vision for a compatible model."
        )

    # Never spend provider credits on an unpriced or unbillable paid model.
    validate_model_billing(model.model_name, model.capabilities)
    adapter = _build_adapter(provider)

    try:
        result = await _generate(
            model, provider, adapter, prompt, attachments, max_tokens=max_tokens, meter=meter
        )
        return result, model
    except ProviderInferenceError as first_error:
        if explicit_selection:
            raise

        fallback_stmt = (
            select(AIModel)
            .join(AIProvider)
            .where(
                AIModel.is_active,
                AIProvider.is_active,
                AIModel.id != model.id,
                *(
                    (AIModel.capabilities["free_tier"].as_boolean().is_(True),)
                    if not settings.ai_billing_enabled
                    else ()
                ),
            )
        )
        if needs_vision:
            fallback_stmt = fallback_stmt.where(
                AIModel.capabilities["supports_vision"].as_boolean().is_(True)
            )

        fallback_stmt = fallback_stmt.order_by(AIModel.priority.asc())
        result = await db.execute(fallback_stmt)
        fallback_model = result.scalars().first()

        if fallback_model is None:
            raise ModelNotAvailableError(
                f"Default model '{model.model_name}' failed: {first_error}"
            ) from first_error

        provider_result = await db.execute(
            select(AIProvider).where(AIProvider.id == fallback_model.provider_id)
        )
        fallback_provider = provider_result.scalar_one()
        validate_model_billing(fallback_model.model_name, fallback_model.capabilities)
        fallback_adapter = _build_adapter(fallback_provider)

        try:
            result = await _generate(
                fallback_model,
                fallback_provider,
                fallback_adapter,
                prompt,
                attachments,
                max_tokens=max_tokens,
                meter=meter,
            )
            return result, fallback_model
        except ProviderInferenceError as fallback_error:
            raise ModelNotAvailableError(
                f"Default model '{model.model_name}' failed: {first_error}; "
                f"fallback '{fallback_model.model_name}' failed: {fallback_error}"
            ) from fallback_error
