"""Read-only live datastore discovery for the admin control plane.

Discovery observes PostgreSQL and MongoDB metadata only. It never executes
user SQL or generic mutation commands and never grants capabilities.
"""

from __future__ import annotations

import asyncio
import base64
import os
from typing import Any

import asyncpg
import httpx
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.database_control_plane.contract import DatastoreKind
from app.database_control_plane.registry import DATABASE_CAPABILITIES

_SYSTEM_DATABASES = {"postgres", "template0", "template1"}
_EXCLUDED_SCHEMAS = {"pg_catalog", "information_schema"}
_KUBE_TOKEN = "/var/run/secrets/kubernetes.io/serviceaccount/token"
_KUBE_CA = "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
_MONGO_SOURCES = (
    {"service": "kobotoolbox", "namespace": "shopno-apps", "secret": "kobotoolbox-mongo-auth", "key": "MONGO_DB_URL"},
)


def _postgres_dsn(database: str) -> str:
    url = make_url(settings.database_url).set(database=database)
    return url.render_as_string(hide_password=False).replace("+asyncpg", "")


def _declared_by_database(kind: DatastoreKind) -> dict[str, list[str]]:
    """Return declarations for one datastore kind; names can collide across engines."""
    result: dict[str, list[str]] = {}
    for item in DATABASE_CAPABILITIES:
        if item.kind != kind:
            continue
        result.setdefault(item.database, []).append(item.service)
    return result


async def _connect(database: str) -> asyncpg.Connection:
    return await asyncio.wait_for(asyncpg.connect(dsn=_postgres_dsn(database)), timeout=3.0)


async def _inspect_database(database: str) -> dict[str, Any]:
    """Inspect one database with a fixed number of metadata round trips.

    Keep catalog discovery independent of table count: issuing three queries
    per table made large databases exceed the endpoint's request deadline.
    """
    conn = await _connect(database)
    try:
        excluded = list(_EXCLUDED_SCHEMAS)
        schemas = [r["schema_name"] for r in await conn.fetch(
            """select schema_name from information_schema.schemata
               where schema_name <> all($1::text[]) order by schema_name""",
            excluded,
        )]
        tables = await conn.fetch(
            """select table_schema, table_name
               from information_schema.tables
               where table_type = 'BASE TABLE'
                 and table_schema <> all($1::text[])
               order by table_schema, table_name""",
            excluded,
        )

        # Fetch each metadata family once per database, then assemble the
        # per-table response in memory. This changes query count from O(tables)
        # to a constant five queries, without reading application row data.
        columns = await conn.fetch(
            """select table_schema, table_name, column_name, data_type,
                      is_nullable, ordinal_position
               from information_schema.columns
               where table_schema <> all($1::text[])
               order by table_schema, table_name, ordinal_position""",
            excluded,
        )
        constraints = await conn.fetch(
            """select tc.table_schema, tc.table_name, tc.constraint_name,
                      tc.constraint_type,
                      array_agg(kcu.column_name order by kcu.ordinal_position) as columns
               from information_schema.table_constraints tc
               left join information_schema.key_column_usage kcu
                 on kcu.constraint_name=tc.constraint_name
                and kcu.constraint_schema=tc.constraint_schema
                and kcu.table_schema=tc.table_schema
                and kcu.table_name=tc.table_name
               where tc.table_schema <> all($1::text[])
               group by tc.table_schema, tc.table_name,
                        tc.constraint_name, tc.constraint_type
               order by tc.table_schema, tc.table_name, tc.constraint_name""",
            excluded,
        )
        indexes = await conn.fetch(
            """select schemaname as table_schema, tablename as table_name,
                      indexname, indexdef
               from pg_indexes
               where schemaname <> all($1::text[])
               order by schemaname, tablename, indexname""",
            excluded,
        )

        table_items: dict[tuple[str, str], dict[str, Any]] = {
            (row["table_schema"], row["table_name"]): {
                "schema": row["table_schema"],
                "name": row["table_name"],
                "columns": [],
                "constraints": [],
                "indexes": [],
            }
            for row in tables
        }
        for row in columns:
            item = table_items.get((row["table_schema"], row["table_name"]))
            if item is not None:
                item["columns"].append({
                    key: row[key]
                    for key in ("column_name", "data_type", "is_nullable", "ordinal_position")
                })
        for row in constraints:
            item = table_items.get((row["table_schema"], row["table_name"]))
            if item is not None:
                item["constraints"].append({
                    "constraint_name": row["constraint_name"],
                    "constraint_type": row["constraint_type"],
                    "columns": row["columns"],
                })
        for row in indexes:
            item = table_items.get((row["table_schema"], row["table_name"]))
            if item is not None:
                item["indexes"].append({
                    "indexname": row["indexname"],
                    "indexdef": row["indexdef"],
                })

        return {
            "database": database,
            "reachable": True,
            "schemas": schemas,
            "tables": list(table_items.values()),
        }
    finally:
        await conn.close()
async def discover_postgres() -> dict[str, Any]:
    """Return the configured PostgreSQL database inventory and safe peer metadata.

    Render's DATABASE_URL identifies the database actually used by this API.
    Inspecting every sibling database adds cross-database connection attempts
    and can exceed the HTTP proxy deadline. Only inspect the configured
    database; report other database names/sizes as uninspected metadata.
    """
    configured_database = make_url(settings.database_url).database or "postgres"
    conn = await _connect(configured_database)
    try:
        rows = await conn.fetch(
            """select datname, pg_size_pretty(pg_database_size(datname)) as size,
                      pg_database_size(datname) as size_bytes
               from pg_database
               where datallowconn and not datistemplate
               order by datname"""
        )
    finally:
        await conn.close()

    declared = _declared_by_database(DatastoreKind.POSTGRESQL)

    async def inspect(row: Any) -> dict[str, Any]:
        name = row["datname"]
        item: dict[str, Any] = {
            "database": name,
            "kind": DatastoreKind.POSTGRESQL.value,
            "size": row["size"],
            "size_bytes": row["size_bytes"],
            "declared_services": declared.get(name, []),
            "declaration_status": "declared" if name in declared else "live_undeclared",
        }
        if name in _SYSTEM_DATABASES:
            item["classification"] = "system"
            item["reachable"] = True
            item["inspection_status"] = "system_database"
            return item
        if name != configured_database:
            item.update({
                "classification": "uninspected",
                "reachable": False,
                "inspection_status": "not_inspected",
            })
            return item
        try:
            # Bound the one configured-database metadata scan below common
            # reverse-proxy request deadlines. No application rows are read.
            item.update(await asyncio.wait_for(_inspect_database(name), timeout=20.0))
            item["classification"] = "application"
            item["inspection_status"] = "inspected"
        except Exception as exc:
            item.update({
                "classification": "application",
                "reachable": False,
                "inspection_status": "inspection_failed",
                "error_type": type(exc).__name__,
            })
        return item

    databases = list(await asyncio.gather(*(inspect(row) for row in rows)))

    declared_only = [
        {"database": name, "services": services, "declaration_status": "declared_not_live"}
        for name, services in sorted(declared.items())
        if not any(d["database"] == name for d in databases)
    ]
    return {
        "configured_database": configured_database,
        "databases": databases,
        "declared_not_live": declared_only,
    }
async def _kubernetes_secret(namespace: str, secret: str, key: str) -> str:
    token = open(_KUBE_TOKEN, encoding="utf-8").read().strip()
    host = os.environ["KUBERNETES_SERVICE_HOST"]
    port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
    url = f"https://{host}:{port}/api/v1/namespaces/{namespace}/secrets/{secret}"
    async with httpx.AsyncClient(verify=_KUBE_CA, timeout=4.0) as client:
        response = await client.get(url, headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
    encoded = response.json()["data"][key]
    return base64.b64decode(encoded).decode()


def _mongo_database_names(client: MongoClient) -> list[str]:
    """Include the URI's configured database even before its first collection exists."""
    try:
        names = {
            name for name in client.list_database_names()
            if name not in {"admin", "config", "local"}
        }
    except PyMongoError:
        # A scoped application user may be allowed to inspect its URI database
        # without the cluster-wide listDatabases privilege.
        names = set()
    try:
        configured = client.get_default_database()
    except Exception:
        configured = None
    if configured is not None:
        names.add(configured.name)
    return sorted(names)


def _mongo_server_metadata(uri: str) -> list[dict[str, Any]]:
    client = MongoClient(uri, serverSelectionTimeoutMS=3000, connectTimeoutMS=3000)
    try:
        database_names = _mongo_database_names(client)
        databases: list[dict[str, Any]] = []
        for database in sorted(database_names):
            db = client[database]
            collections: list[dict[str, Any]] = []
            for name in sorted(db.list_collection_names()):
                collection = db[name]
                # Profile a bounded random sample instead of scanning every document.
                # This endpoint is for responsive metadata discovery, not an exhaustive data audit.
                # A slow/unsupported field-profile query must not hide the whole
                # database from the admin inventory. Preserve the collection entry
                # and report which optional metadata could not be inspected.
                field_profile = "sampled_up_to_500_documents"
                field_profile_error = None
                try:
                    fields = list(collection.aggregate([
                        {"$sample": {"size": 500}},
                        {"$project": {"pairs": {"$objectToArray": "$$ROOT"}}},
                        {"$unwind": "$pairs"},
                        {"$group": {"_id": "$pairs.k", "types": {"$addToSet": {"$type": "$pairs.v"}}}},
                        {"$sort": {"_id": 1}},
                    ], maxTimeMS=5000))
                except PyMongoError as exc:
                    fields = []
                    field_profile = "unavailable"
                    field_profile_error = type(exc).__name__

                try:
                    indexes = [
                        {
                            "name": item["name"],
                            "key": list(item["key"].items()),
                            "unique": bool(item.get("unique", False)),
                        }
                        for item in collection.list_indexes()
                    ]
                    indexes_error = None
                except PyMongoError as exc:
                    indexes = []
                    indexes_error = type(exc).__name__

                try:
                    estimated_documents = collection.estimated_document_count()
                    count_error = None
                except PyMongoError as exc:
                    estimated_documents = None
                    count_error = type(exc).__name__

                collection_item = {
                    "name": name,
                    "estimated_documents": estimated_documents,
                    "field_profile": field_profile,
                    "fields": [
                        {"name": item["_id"], "types": sorted(item["types"])}
                        for item in fields
                    ],
                    "indexes": indexes,
                }
                if field_profile_error:
                    collection_item["field_profile_error"] = field_profile_error
                if indexes_error:
                    collection_item["indexes_error"] = indexes_error
                if count_error:
                    collection_item["count_error"] = count_error
                collections.append(collection_item)
            databases.append({
                "database": database,
                "kind": DatastoreKind.MONGODB.value,
                "reachable": True,
                "collections": collections,
            })
        return databases
    finally:
        client.close()


async def discover_mongodb() -> dict[str, Any]:
    declared = _declared_by_database(DatastoreKind.MONGODB)
    expected_collections: dict[str, set[str]] = {}
    for capability in DATABASE_CAPABILITIES:
        if capability.kind == DatastoreKind.MONGODB:
            expected_collections.setdefault(capability.database, set()).update(
                table.name for table in capability.tables
            )
    databases: list[dict[str, Any]] = []
    for source in _MONGO_SOURCES:
        try:
            uri = await _kubernetes_secret(source["namespace"], source["secret"], source["key"])
            live_databases = await asyncio.to_thread(_mongo_server_metadata, uri)
            for item in live_databases:
                item["kind"] = DatastoreKind.MONGODB.value
                item["service"] = source["service"]
                item["secret"] = f"{source['namespace']}/{source['secret']}"
                item["declared_services"] = declared.get(item["database"], [])
                item["expected_collections"] = sorted(expected_collections.get(item["database"], set()))
                item["declaration_status"] = (
                    "declared" if item["database"] in declared else "live_undeclared"
                )
                item["classification"] = "application"
            databases.extend(live_databases)
        except Exception as exc:
            expected_names = sorted(
                capability.database for capability in DATABASE_CAPABILITIES
                if capability.kind == DatastoreKind.MONGODB
                and source["service"] in declared.get(capability.database, [])
            )
            if not expected_names:
                expected_names = [""]
            for expected_database in expected_names:
                databases.append({
                    "database": expected_database or None,
                    "kind": DatastoreKind.MONGODB.value,
                    "service": source["service"],
                    "secret": f"{source['namespace']}/{source['secret']}",
                    "declared_services": declared.get(expected_database, []),
                    "expected_collections": sorted(expected_collections.get(expected_database, set())),
                    "declaration_status": "source_unavailable",
                    "reachable": False,
                    "error_type": type(exc).__name__,
                })
    return {"databases": databases}


async def reconcile_postgres() -> dict[str, Any]:
    """Small, bounded reconciliation suitable for an authenticated admin call."""
    result = await discover_postgres()
    live = result["databases"]
    mongo = await discover_mongodb()
    return {
        "version": 2,
        "source": "live-postgresql-and-mongodb",
        "read_only": True,
        "sql_endpoint": True,
        "sql_mutation_requires_platform_admin": True,
        "mongo_write_endpoint": False,
        "summary": {
            "live_databases": len(live),
            "reachable_databases": sum(1 for d in live if d.get("reachable")),
            "live_undeclared": sum(1 for d in live if d.get("declaration_status") == "live_undeclared"),
            "declared_not_live": len(result["declared_not_live"]),
            "mongo_sources": len(_MONGO_SOURCES),
            "mongo_reachable": sum(1 for d in mongo["databases"] if d.get("reachable")),
            "mongo_databases": len(mongo["databases"]),
            "mongo_collections": sum(len(d.get("collections", [])) for d in mongo["databases"]),
        },
        "postgres": result,
        "mongodb": mongo,
    }
