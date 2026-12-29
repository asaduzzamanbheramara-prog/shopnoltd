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
