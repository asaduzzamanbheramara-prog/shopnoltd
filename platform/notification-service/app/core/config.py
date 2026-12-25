from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "shopnoltd-notification-service"
    env: str = "production"
    database_url: str = "postgresql+asyncpg://shopno:shopno@postgres.shopno-data.svc.cluster.local:5432/notifications"
    redis_url: str = "redis://redis.shopno-data.svc.cluster.local:6379/3"
    cors_origins: str = "https://*.shopnoltd.dpdns.org"
    keycloak_issuer: str = "https://auth.shopnoltd.dpdns.org/realms/shopnoltd"
    keycloak_jwks_url: str | None = None
    keycloak_audience: str = "api-service"
    smtp_host: str = "mailcow.shopno-apps.svc.cluster.local"
    smtp_port: int = 587
    smtp_user: str = "noreply@shopnoltd.dpdns.org"
    smtp_password: str = ""
    smtp_from: str = "Shopnoltd <noreply@shopnoltd.dpdns.org>"
    fcm_server_key: str = ""
    twilio_sid: str = ""
    twilio_token: str = ""
    auto_create_schema: bool = False

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cors_origin_regex(self) -> str:
        # allow_origins does exact string matching in Starlette's CORSMiddleware,
        # so a literal "*" embedded in a domain string (e.g. "https://*.shopnoltd.dpdns.org")
        # never actually matches any real browser Origin header. This regex matches
        # the bare root domain and any subdomain instead.
        return r"^https://([a-z0-9-]+\.)*shopnoltd\.dpdns\.org$"


settings = Settings()
