from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app, DETAIL_SQL, LIST_SQL


class FakePool:
    def __init__(self):
        self.closed = False
        self.rows = [{
            "id": "post-1",
            "title": "Published article",
            "slug": "published-article",
            "excerpt": "Summary",
            "content": "Body",
            "cover_image": None,
            "status": "published",
            "published_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
            "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
            "updated_at": datetime(2026, 1, 2, tzinfo=timezone.utc),
        }]
        self.calls = []
        self.schema_compatible = True

    def acquire(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def close(self):
        self.closed = True

    async def fetch(self, query, *args):
        self.calls.append((query, args))
        return self.rows

    async def fetchrow(self, query, *args):
        self.calls.append((query, args))
        return self.rows[0] if args == ("published-article",) else None

    async def fetchval(self, query, *args):
        self.calls.append((query, args))
        if query.strip() == "SELECT 1":
            return 1
        if "to_regclass('public.blog_posts')" in query:
            return self.schema_compatible
        return args == ("published-article",)


@pytest.fixture
def client(monkeypatch):
    fake_pool = FakePool()
    captured = {}

    async def fake_create_pool(**kwargs):
        captured.update(kwargs)
        return fake_pool

    monkeypatch.setenv("EDITORIAL_DATABASE_URL", "postgresql://readonly:test@localhost/editorial")
    monkeypatch.setattr("app.main.asyncpg.create_pool", fake_create_pool)
    with TestClient(app) as test_client:
        assert captured["ssl"] == "require"
        assert captured["max_size"] == 3
        assert captured["server_settings"]["default_transaction_read_only"] == "on"
        yield test_client
    assert fake_pool.closed


def test_list_returns_existing_public_contract_and_cache_headers(client):
    response = client.get("/api/v2/blog?limit=7&offset=2")
    assert response.status_code == 200
    item = response.json()[0]
    assert set(item) == {
        "id", "title", "slug", "excerpt", "content", "cover_image",
        "status", "published_at", "created_at", "updated_at",
    }
    assert item["status"] == "published"
    assert response.headers["cache-control"].startswith("public, max-age=60")
    assert response.headers["x-content-type-options"] == "nosniff"
    query, args = app.state.pool.calls[-1]
    assert query == LIST_SQL
    assert args == ()
    assert "LIMIT 20 OFFSET 0" in query


def test_detail_only_returns_published_slug_and_preserves_contract(client):
    response = client.get("/api/v2/blog/published-article")
    assert response.status_code == 200
    assert response.json()["slug"] == "published-article"
    query, args = app.state.pool.calls[-1]
    assert query == DETAIL_SQL
    assert args == ("published-article",)


def test_missing_or_unpublished_slug_is_not_found(client):
    response = client.get("/api/v2/blog/draft-or-missing")
    assert response.status_code == 404


def test_existing_facade_ignores_pagination_query_parameters(client):
    response = client.get("/api/v2/blog?limit=1&offset=999")
    assert response.status_code == 200
    query, args = app.state.pool.calls[-1]
    assert "LIMIT 20 OFFSET 0" in query
    assert args == ()


def test_write_methods_are_not_exposed(client):
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        response = client.request(method, "/api/v2/blog")
        assert response.status_code == 405


def test_head_detail_checks_published_visibility(client):
    assert client.head("/api/v2/blog/published-article").status_code == 200
    assert client.head("/api/v2/blog/draft-or-missing").status_code == 404


def test_health_and_readiness(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_readiness_rejects_incompatible_editorial_schema(client):
    app.state.pool.schema_compatible = False
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"detail": "Editorial database schema is not compatible"}


def test_docs_and_openapi_are_disabled(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
