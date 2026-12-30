import ipaddress
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict


CLOUD_DOWNSTREAM_URLS = (
    "AI_PLATFORM_URL",
    "AD_SERVICE_URL",
    "ANALYTICS_SERVICE_URL",
    "BILLING_SERVICE_URL",
    "DOMAIN_SERVICE_URL",
    "EXCHANGE_SERVICE_URL",
    "FREE_DOMAIN_SERVICE_URL",
    "LIVE_SERVICE_URL",
    "MEET_SERVICE_URL",
    "MESSAGING_SERVICE_URL",
    "NOTIFICATION_SERVICE_URL",
    "OAUTH_SERVICE_URL",
    "PAYMENT_SERVICE_URL",
    "SOCIAL_SERVICE_URL",
    "STORAGE_SERVICE_URL",
)

# Explicit HTTPS-only public service origins used for the temporary Cloudflare
# bridge. Keep this exact-host allowlist narrow; never permit arbitrary *.dpdns.org
# targets from a cloud API process.
APPROVED_CLOUD_BRIDGE_HOSTS = frozenset({
    "ads-api.shopnoltd.dpdns.org",
    "ads.shopnoltd.dpdns.org",
    "analytics-service.shopnoltd.dpdns.org",
    "billing.shopnoltd.dpdns.org",
    "domain.shopnoltd.dpdns.org",
    "exchange.shopnoltd.dpdns.org",
    "free-domains.shopnoltd.dpdns.org",
    "freedomain.shopnoltd.dpdns.org",
    "freedomain-service.shopnoltd.dpdns.org",
    "live.shopnoltd.dpdns.org",
    "meet.shopnoltd.dpdns.org",
    "notification.shopnoltd.dpdns.org",
    "oauth.shopnoltd.dpdns.org",
    "payment-service.shopnoltd.dpdns.org",
    "social.shopnoltd.dpdns.org",
    "storage.shopnoltd.dpdns.org",
    "storage-service.shopnoltd.dpdns.org",
})


def _is_local_or_cluster_host(host: str | None) -> bool:
    if not host:
        return True
    host = host.lower().rstrip(".")
    if (
        host in {"localhost", "localhost.localdomain"}
        or host.endswith(".localhost")
        or host.endswith(".internal")
        or host.endswith(".dpdns.org")
        or host.endswith(".svc")
        or host.endswith(".svc.cluster.local")
        or host.endswith(".cluster.local")
    ):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_unspecified
        or address.is_reserved
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    app_name: str = "shopnoltd-api-service"
    env: str = "production"
    database_url: str
    # Set false only after the target database schema is migrated and verified.
    auto_migrate_database: bool = True
    # Set true only on cloud deployments; it makes startup fail closed if
    # automatic schema/data mutation has not been explicitly disabled.
    cloud_runtime: bool = False
    redis_url: str = "redis://redis.shopno-data.svc.cluster.local:6379/0"
    ai_platform_url: str | None = None
    ad_service_url: str | None = None
    analytics_service_url: str | None = None
    billing_service_url: str | None = None
    domain_service_url: str | None = None
    exchange_service_url: str | None = None
    free_domain_service_url: str | None = None
    live_service_url: str | None = None
    meet_service_url: str | None = None
    messaging_service_url: str | None = None
    notification_service_url: str | None = None
    oauth_service_url: str | None = None
    payment_service_url: str | None = None
    social_service_url: str | None = None
    storage_service_url: str | None = None
    cors_origins: str = ""
    keycloak_issuer: str = "https://auth.shopnoltd.dpdns.org/realms/shopnoltd"
    keycloak_jwks_url: str | None = None
    keycloak_audience: str = "api-service"

    def validate_cloud_runtime_dependencies(self) -> None:
        """Reject unsafe cloud dependencies; missing optional services stay unavailable."""
        if not self.cloud_runtime:
            return

        problems: list[str] = []
        if self.auto_migrate_database:
            problems.append("AUTO_MIGRATE_DATABASE must be false; apply reviewed migrations separately")
        database_host = urlparse(self.database_url).hostname
        if _is_local_or_cluster_host(database_host):
            problems.append("DATABASE_URL must target the managed cloud database")

        redis_host = urlparse(self.redis_url).hostname
        if _is_local_or_cluster_host(redis_host):
            problems.append("REDIS_URL must target a reachable managed cloud Redis service")

        # Downstream adapters may use the explicitly approved HTTPS Cloudflare
        # bridge while their K3s workloads are migrated to cloud-native services.
        # Missing optional services still fail closed with HTTP 503.
        invalid = []
        for name in CLOUD_DOWNSTREAM_URLS:
            raw = (getattr(self, name.lower()) or "").strip()
            if not raw:
                continue
            parsed = urlparse(raw)
            host = (parsed.hostname or "").lower().rstrip(".")
            approved_bridge = (
                parsed.scheme == "https"
                and host in APPROVED_CLOUD_BRIDGE_HOSTS
                and not parsed.username
                and not parsed.password
            )
            if parsed.scheme not in {"http", "https"} or (
                _is_local_or_cluster_host(host) and not approved_bridge
            ):
                invalid.append(name)
        if invalid:
            problems.append("downstream URLs must use reachable cloud hosts or approved HTTPS bridge hosts: " + ", ".join(invalid))

        if "keycloak_issuer" not in self.model_fields_set or not self.keycloak_issuer.strip():
            problems.append("KEYCLOAK_ISSUER must be explicitly configured for cloud identity")
        if "keycloak_audience" not in self.model_fields_set or not self.keycloak_audience.strip():
            problems.append("KEYCLOAK_AUDIENCE must be explicitly configured for cloud identity")

        if problems:
            raise RuntimeError("CLOUD_RUNTIME dependency validation failed: " + "; ".join(problems))

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip() and "*" not in o]

    @property
    def cors_origin_regex(self) -> str:
        return r"^https://([a-z0-9-]+\.)*shopnoltd\.dpdns\.org$"


settings = Settings()
