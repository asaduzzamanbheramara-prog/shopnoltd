"""Idempotent bootstrap for production AI providers/models.

Provider credentials are supplied only through Kubernetes secrets/environment
variables. No credential is persisted in source control.
"""

from __future__ import annotations

import os

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_secret, encrypt_secret
from app.db.models import AIModel, AIProvider, ProviderType


PROVIDERS = (
    {
        "env_key": "OPENAI_API_KEY",
        "name": "OpenAI",
        "provider_type": ProviderType.openai,
        "base_url": "https://api.openai.com/v1",
        "model_env": "OPENAI_AI_MODEL",
        "default_model": "gpt-4.1-mini",
        "display_name": "GPT-4.1 mini",
        "priority": 20,
    },
    {
        "env_key": "ANTHROPIC_API_KEY",
        "name": "Anthropic",
        "provider_type": ProviderType.anthropic,
        "base_url": "https://api.anthropic.com/v1",
        "model_env": "ANTHROPIC_AI_MODEL",
        "default_model": "claude-sonnet-5-5",
        "display_name": "Claude Sonnet 5.5",
        "priority": 50,
    },
    {
        "env_key": "GOOGLE_AI_API_KEY",
        "name": "Google Gemini",
        "provider_type": ProviderType.google,
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "model_env": "GOOGLE_AI_MODEL",
        "default_model": "gemini-2.5-flash",
        "display_name": "Gemini Flash",
        "priority": 5,
    },
    {
        "env_key": "GROQ_API_KEY",
        "name": "Groq",
        "provider_type": ProviderType.custom,
        "base_url": "https://api.groq.com/openai/v1",
        "model_env": "GROQ_AI_MODEL",
        "default_model": "openai/gpt-oss-120b",
        "display_name": "Groq GPT-OSS 120B",
        "priority": 20,
    },
    {
        "env_key": "OPENROUTER_API_KEY",
        "name": "OpenRouter",
        "provider_type": ProviderType.custom,
        "base_url": "https://openrouter.ai/api/v1",
        "model_env": "OPENROUTER_AI_MODEL",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "display_name": "OpenRouter Llama 3.3 70B Free",
        "priority": 30,
    },
    {
        "env_key": "CEREBRAS_API_KEY",
        "name": "Cerebras",
        "provider_type": ProviderType.custom,
        "base_url": "https://api.cerebras.ai/v1",
        "model_env": "CEREBRAS_AI_MODEL",
        "default_model": "gpt-oss-120b",
        "display_name": "Cerebras GPT-OSS 120B",
        "priority": 40,
    },
)


def _provider_api_key(spec: dict[str, str]) -> str:
    """Read the configured provider key, preserving the legacy Gemini alias."""
    api_key = os.getenv(spec["env_key"], "").strip()
    if not api_key and spec["env_key"] == "GOOGLE_AI_API_KEY":
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
    return api_key


# These Google Gemini Developer API models have a published Standard Free Tier.
# This is eligibility metadata only: the configured Google project must remain on
# Google's Free Tier and within its quotas to avoid charges.
FREE_TIER_MODELS = {
    ("Google Gemini", "gemini-2.5-flash"),
    # Confirmed on the configured Google AI Studio Free Tier project/quota.
    ("Google Gemini", "gemini-3.5-flash-lite"),
}


def _is_free_tier_eligible(provider_name: str, model_name: str) -> bool:
    return model_name.endswith(":free") or (provider_name, model_name) in FREE_TIER_MODELS


async def bootstrap_providers(db: AsyncSession) -> int:
    """Create/update configured providers and models; skip absent credentials."""
    configured = 0

    for spec in PROVIDERS:
        api_key = _provider_api_key(spec)
        if not api_key:
            continue

        result = await db.execute(select(AIProvider).where(AIProvider.name == spec["name"]))
        provider = result.scalar_one_or_none()
        if provider is None:
            provider = AIProvider(
                name=spec["name"],
                provider_type=spec["provider_type"],
                api_key_encrypted=encrypt_secret(api_key),
                base_url=spec["base_url"],
                is_active=True,
                extra_config={},
            )
            db.add(provider)
            await db.flush()
        else:
            provider.provider_type = spec["provider_type"]
            provider.base_url = spec["base_url"]
            provider.is_active = True
            stored_key = None
            if provider.api_key_encrypted:
                try:
                    stored_key = decrypt_secret(provider.api_key_encrypted)
                except ValueError:
                    stored_key = None
            if stored_key != api_key:
                provider.api_key_encrypted = encrypt_secret(api_key)

        model_name = os.getenv(spec["model_env"], spec["default_model"]).strip()
        model_result = await db.execute(
            select(AIModel).where(
                AIModel.provider_id == provider.id,
                AIModel.model_name == model_name,
            )
        )
        model = model_result.scalar_one_or_none()
        if model is None:
            model = AIModel(
                provider_id=provider.id,
                model_name=model_name,
                display_name=spec["display_name"],
                is_active=True,
                is_default=False,
                priority=spec["priority"],
                capabilities={
                    "chat": True,
                    # Only models explicitly identified as free-tier are eligible for Auto.
                    "free_tier": _is_free_tier_eligible(spec["name"], model_name),
                    **(
                        {"supports_vision": True}
                        if (
                            spec["env_key"] == "GOOGLE_AI_API_KEY"
                            and model_name == "gemini-2.5-flash"
                        )
                        else {}
                    ),
                },
            )
            db.add(model)
        else:
            model.is_active = True
            model.priority = spec["priority"]
            capabilities = dict(model.capabilities or {})
            if _is_free_tier_eligible(spec["name"], model_name):
                capabilities["free_tier"] = True
            if (
                spec["env_key"] == "GOOGLE_AI_API_KEY"
                and model_name == "gemini-2.5-flash"
            ):
                capabilities["supports_vision"] = True
            model.capabilities = capabilities

        configured += 1

    if configured:
        await db.flush()
        active_models = await db.execute(
            select(AIModel)
            .join(AIProvider, AIProvider.id == AIModel.provider_id)
            .where(AIModel.is_active.is_(True), AIProvider.is_active.is_(True))
            .order_by(AIModel.priority.asc(), AIModel.id.asc())
        )
        models = list(active_models.scalars())
        for candidate in models:
            candidate.is_default = False
        if models:
            models[0].is_default = True
        await db.commit()

    return configured
