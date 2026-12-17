import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/postgres")

from fastapi import HTTPException

from app.api.database_control import _guarded_sql_table_references
from app.database_control_plane.contract import DatastoreKind
from app.database_control_plane import discovery
from app.database_control_plane.discovery import _declared_by_database, _postgres_dsn


def test_declared_database_map_preserves_service_ownership():
    data = _declared_by_database(DatastoreKind.POSTGRESQL)
    assert "shopnoltd" in data
    assert "api-service" in data["shopnoltd"]
    assert "ai-platform" in data["ai"]


def test_postgres_dsn_replaces_only_database_name():
    dsn = _postgres_dsn("example_database")
    assert "example_database" in dsn
    assert "+asyncpg" not in dsn



def test_sql_guard_resolves_simple_table_references():
    assert _guarded_sql_table_references("SELECT id FROM public.posts WHERE id = 1") == {("public", "posts")}


def test_sql_guard_resolves_quoted_identifiers():
    assert _guarded_sql_table_references('SELECT * FROM "public"."transactions"') == {("public", "transactions")}


def test_sql_guard_rejects_comma_separated_from_lists():
    try:
        _guarded_sql_table_references("SELECT * FROM public.posts, public.transactions")
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("comma-separated FROM lists must fail closed")


def test_sql_guard_rejects_unresolved_table_reference():
    try:
        _guarded_sql_table_references("SELECT * FROM")
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("unresolved table references must fail closed")



def test_inspect_database_batches_catalog_queries(monkeypatch):
    import asyncio

    class FakeConnection:
        def __init__(self):
            self.queries = []

        async def fetch(self, query, *args):
            self.queries.append(query)
            if "information_schema.schemata" in query:
                return [{"schema_name": "public"}]
            if "information_schema.tables" in query:
                return [{"table_schema": "public", "table_name": "orders"}]
            if "information_schema.columns" in query:
                return [{
                    "table_schema": "public", "table_name": "orders",
                    "column_name": "id", "data_type": "bigint",
                    "is_nullable": "NO", "ordinal_position": 1,
                }]
            if "information_schema.table_constraints" in query:
                return [{
                    "table_schema": "public", "table_name": "orders",
                    "constraint_name": "orders_pkey", "constraint_type": "PRIMARY KEY",
                    "columns": ["id"],
                }]
            if "from pg_indexes" in query:
                return [{
                    "table_schema": "public", "table_name": "orders",
                    "indexname": "orders_pkey", "indexdef": "CREATE UNIQUE INDEX orders_pkey",
                }]
            raise AssertionError("unexpected catalog query")

        async def close(self):
            return None

    connection = FakeConnection()

    async def fake_connect(database):
        assert database == "testdb"
        return connection

    monkeypatch.setattr(discovery, "_connect", fake_connect)
    result = asyncio.run(discovery._inspect_database("testdb"))

    assert len(connection.queries) == 5
    assert result["schemas"] == ["public"]
    assert result["tables"] == [{
        "schema": "public",
        "name": "orders",
        "columns": [{
            "column_name": "id", "data_type": "bigint",
            "is_nullable": "NO", "ordinal_position": 1,
        }],
        "constraints": [{
            "constraint_name": "orders_pkey",
            "constraint_type": "PRIMARY KEY",
            "columns": ["id"],
        }],
        "indexes": [{
            "indexname": "orders_pkey",
            "indexdef": "CREATE UNIQUE INDEX orders_pkey",
        }],
    }]



def test_live_database_catalog_attaches_fail_closed_table_capabilities(monkeypatch):
    import asyncio
    from app.api import database_control_plane

    async def fake_discover_postgres():
        return {
            "configured_database": "testdb",
            "databases": [{
                "database": "testdb",
                "kind": "postgresql",
                "classification": "application",
                "reachable": True,
                "tables": [{
                    "schema": "public",
                    "name": "orders",
                    "columns": [{"column_name": "id", "data_type": "bigint"}],
                }],
            }],
            "declared_not_live": [],
        }

    monkeypatch.setattr(database_control_plane, "discover_postgres", fake_discover_postgres)
    result = asyncio.run(database_control_plane.database_live_catalog({}))

    assert result["source"] == "live-postgresql"
    assert result["configured_database"] == "testdb"
    assert result["read_only"] is True
    assert result["summary"]["reachable_databases"] == 1
    table = result["databases"][0]["tables"][0]
    assert table["capability"]["status"] == "discovered_read_only"
    assert table["capability"]["readable"] is False
    assert table["capability"]["writable"] is False
    assert table["capability"]["protected_reason"]


def test_discover_postgres_inspects_only_configured_database(monkeypatch):
    import asyncio

    class FakeConnection:
        async def fetch(self, query):
            assert "from pg_database" in query
            return [
                {"datname": "neondb", "size": "11 MB", "size_bytes": 11534336},
                {"datname": "postgres", "size": "8 MB", "size_bytes": 8388608},
                {"datname": "shopnoltd_db", "size": "11 MB", "size_bytes": 11534336},
            ]

        async def close(self):
            return None

    inspected = []

    async def fake_connect(database):
        assert database == "shopnoltd_db"
        return FakeConnection()

    async def fake_inspect(database):
        inspected.append(database)
        return {
            "database": database,
            "reachable": True,
            "schemas": ["public"],
            "tables": [{"schema": "public", "name": "users", "columns": [{"column_name": "id"}]}],
        }

    monkeypatch.setattr(
        discovery.settings,
        "database_url",
        "postgresql+asyncpg://test:test@localhost/shopnoltd_db",
    )
    monkeypatch.setattr(discovery, "_connect", fake_connect)
    monkeypatch.setattr(discovery, "_inspect_database", fake_inspect)

    result = asyncio.run(discovery.discover_postgres())
    databases = {item["database"]: item for item in result["databases"]}

    assert result["configured_database"] == "shopnoltd_db"
    assert inspected == ["shopnoltd_db"]
    assert databases["shopnoltd_db"]["reachable"] is True
    assert databases["shopnoltd_db"]["inspection_status"] == "inspected"
    assert databases["neondb"]["classification"] == "uninspected"
    assert databases["neondb"]["inspection_status"] == "not_inspected"
    assert databases["postgres"]["classification"] == "system"
