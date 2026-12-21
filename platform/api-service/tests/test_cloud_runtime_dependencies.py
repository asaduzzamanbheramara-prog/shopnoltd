"""Cloud runtime rejects unsafe endpoints but tolerates absent optional adapters."""
import pytest

from app.core.config import CLOUD_DOWNSTREAM_URLS, Settings


def _cloud_settings():
    return Settings(
        database_url="postgresql+asyncpg://shopnoltd:secret@neon.example.net/shopnoltd",
        redis_url="rediss://redis.example.net:6380/0",
        cloud_runtime=True,
        auto_migrate_database=False,
        keycloak_issuer="https://auth.example.net/realms/shopnoltd",
        keycloak_audience="api-service",
    )


def _set_valid_downstreams(monkeypatch):
    for name in CLOUD_DOWNSTREAM_URLS:
        monkeypatch.setenv(name, f"https://{name.lower().replace('_', '-')}.example.net")
    monkeypatch.setenv("KEYCLOAK_ISSUER", "https://auth.example.net/realms/shopnoltd")
    monkeypatch.setenv("KEYCLOAK_AUDIENCE", "api-service")


def test_non_cloud_runtime_does_not_require_cloud_endpoints(monkeypatch):
    for name in CLOUD_DOWNSTREAM_URLS:
        monkeypatch.delenv(name, raising=False)
    Settings(
        database_url="postgresql+asyncpg://user:pass@localhost/test",
        cloud_runtime=False,
    ).validate_cloud_runtime_dependencies()


def test_cloud_runtime_accepts_explicit_external_dependencies(monkeypatch):
    _set_valid_downstreams(monkeypatch)
    _cloud_settings().validate_cloud_runtime_dependencies()


def test_cloud_runtime_rejects_automatic_database_migrations(monkeypatch):
    _set_valid_downstreams(monkeypatch)
    settings = _cloud_settings().model_copy(update={"auto_migrate_database": True})

    with pytest.raises(RuntimeError, match="AUTO_MIGRATE_DATABASE must be false"):
        settings.validate_cloud_runtime_dependencies()


def test_cloud_runtime_allows_missing_downstream_urls(monkeypatch):
    for name in CLOUD_DOWNSTREAM_URLS:
        monkeypatch.delenv(name, raising=False)

    # The API may start during a staged rollout. Missing adapters remain empty,
    # are reported as not_configured, and their proxy routes fail closed with 503.
    _cloud_settings().validate_cloud_runtime_dependencies()


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://192.168.1.20:8080",
        "https://api.shopnoltd.dpdns.org",
        "http://payments.default.svc.cluster.local:8080",
    ],
)
def test_cloud_runtime_rejects_local_or_cluster_downstream_urls(monkeypatch, url):
    _set_valid_downstreams(monkeypatch)
    monkeypatch.setenv(CLOUD_DOWNSTREAM_URLS[0], url)

    with pytest.raises(RuntimeError, match="downstream URLs must use reachable cloud hosts"):
        _cloud_settings().validate_cloud_runtime_dependencies()


@pytest.mark.parametrize(
    ("database_url", "redis_url"),
    [
        ("postgresql+asyncpg://user:pass@localhost/test", "rediss://redis.example.net:6380/0"),
        ("postgresql+asyncpg://user:pass@neon.example.net/test", "redis://redis.default.svc.cluster.local:6379/0"),
    ],
)
def test_cloud_runtime_rejects_local_database_or_redis(monkeypatch, database_url, redis_url):
    _set_valid_downstreams(monkeypatch)
    settings = _cloud_settings().model_copy(
        update={"database_url": database_url, "redis_url": redis_url}
    )

    with pytest.raises(RuntimeError, match="CLOUD_RUNTIME dependency validation failed"):
        settings.validate_cloud_runtime_dependencies()
