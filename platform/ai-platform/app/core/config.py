from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=False,
        extra="ignore",
    )

    env: str = "production"
    app_name: str = "shopnoltd-ai-platform"

    database_url: str = (
        "postgresql+asyncpg://shopno:shopno@postgres.shopno-data.svc.cluster.local:5432/ai"
    )
    redis_url: str = "redis://redis.shopno-data.svc.cluster.local:6379/0"
    cors_origins: str = "https://*.shopnoltd.dpdns.org"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    llm_model: str = "microsoft/Phi-3-mini-4k-instruct"
    llm_url: str = "http://ollama.shopno-apps.svc.cluster.local:11434"
    inference_timeout_seconds: int = 120
    model_sync_interval_hours: float = 6.0
    ai_key_encryption_key: str | None = None
    storage_service_url: str = "http://storage-service.shopno-platform.svc.cluster.local:80"
    media_service_url: str = "http://media-service.shopno-platform.svc.cluster.local"
    media_service_token: str | None = None
    media_service_timeout_seconds: int = 120
    keycloak_issuer: str = "https://auth.shopnoltd.dpdns.org/realms/shopnoltd"
    keycloak_audience: str = "ai-platform"
    # Billing remains off until operators set explicit prices and service credentials.
    ai_billing_enabled: bool = False
    payment_service_url: str = "http://payment-service.shopno-payments.svc.cluster.local:80"
    payment_ai_usage_internal_api_key: str | None = None
    ai_model_prices_bdt_per_1k: str = "{}"
    # Preferred map: {"model-id":{"input":"BDT per 1M","output":"BDT per 1M"}}.
    ai_model_pricing_bdt_per_1m: str = "{}"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def cors_origin_regex(self) -> str:
        return r"^https://([a-z0-9-]+\.)*shopnoltd\.dpdns\.org$"


settings = Settings()
