import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.services.model_router import ModelNotAvailableError, _resolve_model


def test_auto_model_resolution_filters_paid_models_from_default_and_fallback():
    db = MagicMock()
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    db.execute = AsyncMock(return_value=result)

    with pytest.raises(ModelNotAvailableError, match="free-tier"):
        asyncio.run(_resolve_model(db, model_name=None))

    statements = [call.args[0] for call in db.execute.await_args_list]
    assert len(statements) == 2
    for statement in statements:
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "->>" in str(compiled)
        assert "free_tier" in compiled.params.values()


def test_auto_model_resolution_filters_non_vision_models_for_vision_requests():
    db = MagicMock()
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    db.execute = AsyncMock(return_value=result)

    with pytest.raises(ModelNotAvailableError, match="vision support"):
        asyncio.run(_resolve_model(db, model_name=None, require_vision=True))

    statements = [call.args[0] for call in db.execute.await_args_list]
    assert len(statements) == 2
    for statement in statements:
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "supports_vision" in compiled.params.values()
        assert "free_tier" in compiled.params.values()


def test_auto_inference_tries_all_free_fallbacks_until_one_succeeds():
    from app.services.model_router import ProviderInferenceError, run_inference

    primary_provider = SimpleNamespace(id=uuid4(), name="Primary")
    fallback_provider_one = SimpleNamespace(id=uuid4(), name="Fallback One")
    fallback_provider_two = SimpleNamespace(id=uuid4(), name="Fallback Two")
    primary = SimpleNamespace(
        id=uuid4(), provider_id=primary_provider.id, model_name="primary-free",
        capabilities={"free_tier": True},
    )
    fallback_one = SimpleNamespace(
        id=uuid4(), provider_id=fallback_provider_one.id, model_name="fallback-free-one",
        capabilities={"free_tier": True},
    )
    fallback_two = SimpleNamespace(
        id=uuid4(), provider_id=fallback_provider_two.id, model_name="fallback-free-two",
        capabilities={"free_tier": True},
    )

    def query_result(*, first=None, all_items=None, one=None):
        result = MagicMock()
        result.scalars.return_value.first.return_value = first
        result.scalars.return_value.all.return_value = all_items or []
        result.scalar_one.return_value = one
        return result

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[
        query_result(first=primary),                 # resolve default free model
        query_result(one=primary_provider),          # primary provider
        query_result(all_items=[fallback_one, fallback_two]),
        query_result(one=fallback_provider_one),
        query_result(one=fallback_provider_two),
    ])
    successful_result = SimpleNamespace(text="recovered", tokens_used=3)
    adapters = [object(), object(), object()]

    with patch("app.services.model_router._build_adapter", side_effect=adapters), patch(
        "app.services.model_router._generate",
        new=AsyncMock(side_effect=[
            ProviderInferenceError("primary quota exhausted", 429),
            ProviderInferenceError("fallback one unavailable", 503),
            successful_result,
        ]),
    ) as generate:
        result, selected = asyncio.run(
            run_inference(db=db, prompt="hello", model_name=None)
        )

    assert result is successful_result
    assert selected is fallback_two
    assert generate.await_count == 3


def test_explicit_model_failure_does_not_switch_to_another_model():
    from app.services.model_router import ProviderInferenceError, run_inference

    provider = SimpleNamespace(id=uuid4(), name="Chosen Provider")
    selected = SimpleNamespace(
        id=uuid4(), provider_id=provider.id, model_name="user-selected",
        capabilities={"free_tier": False},
    )
    result = MagicMock()
    result.scalars.return_value.first.return_value = selected
    provider_result = MagicMock()
    provider_result.scalar_one.return_value = provider
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[result, provider_result])

    with patch("app.services.model_router._build_adapter", return_value=object()), patch(
        "app.services.model_router._generate",
        new=AsyncMock(side_effect=ProviderInferenceError("unavailable", 503)),
    ) as generate:
        with pytest.raises(ProviderInferenceError, match="unavailable"):
            asyncio.run(
                run_inference(db=db, prompt="hello", model_name="user-selected")
            )

    assert generate.await_count == 1
    assert db.execute.await_count == 2


def test_catalog_sync_deactivates_retired_gemini_model_and_clears_free_flag():
    from app.services.model_catalog import sync_provider_models

    provider = SimpleNamespace(
        id=uuid4(),
        name="Google Gemini",
        provider_type=SimpleNamespace(value="google"),
    )
    retired_model = SimpleNamespace(
        is_active=True,
        is_default=True,
        capabilities={"free_tier": True, "chat": True},
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = retired_model
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    db.flush = AsyncMock()

    adapter = SimpleNamespace(list_models=AsyncMock(return_value=[]))
    with patch("app.services.model_catalog._build_adapter", return_value=adapter):
        report = asyncio.run(sync_provider_models(db, provider, activation="all"))

    assert retired_model.is_active is False
    assert retired_model.is_default is False
    assert retired_model.capabilities["free_tier"] is False
    assert retired_model.capabilities["retired"] is True
    assert report["retired"] == 1
