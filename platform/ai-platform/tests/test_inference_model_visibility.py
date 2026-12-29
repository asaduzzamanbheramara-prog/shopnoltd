from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from app.api.inference import list_active_models
from app.core.config import settings


class CapturingSession:
    def __init__(self):
        self.statement = None

    async def execute(self, statement):
        self.statement = statement
        return SimpleNamespace(all=lambda: [])


@pytest.mark.asyncio
async def test_model_list_hides_paid_models_when_wallet_billing_is_disabled(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", False)
    db = CapturingSession()

    result = await list_active_models(_user={"sub": "test-user"}, db=db)

    sql = str(db.statement.compile(dialect=postgresql.dialect()))
    assert result == []
    assert "free_tier" in sql
    assert "IS true" in sql


@pytest.mark.asyncio
async def test_model_list_does_not_apply_free_tier_filter_when_wallet_billing_is_enabled(monkeypatch):
    monkeypatch.setattr(settings, "ai_billing_enabled", True)
    db = CapturingSession()

    result = await list_active_models(_user={"sub": "test-user"}, db=db)

    sql = str(db.statement.compile(dialect=postgresql.dialect()))
    assert result == []
    assert "free_tier" not in sql
