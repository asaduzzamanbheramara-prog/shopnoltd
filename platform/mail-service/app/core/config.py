from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    env: str = "production"
    app_name: str = "shopnoltd-mail-service"
    database_url: str = (
        "postgresql+asyncpg://shopno:shopno@postgres.shopno-data.svc.cluster.local:5432/mail"
    )
    redis_url: str = "redis://redis.shopno-data.svc.cluster.local:6379/0"
    cors_origins: str = "https://*.shopnoltd.dpdns.org"
    # DMS provisioning is opt-in until the authenticated in-cluster agent is deployed.
    mail_provider: str = "smtp"
    dms_provisioner_url: str = ""
    dms_provisioner_token: str = ""
    dms_provisioner_ca_bundle: str = ""
    dms_domain_authorization_key: str = ""
    oauth_service_url: str = ""
    oauth_service_internal_key: str = ""
    mailcow_api_url: str = "https://mail.shopnoltd.dpdns.org/api/v1"
    mailcow_api_key: str = "CHANGE_ME_MAILCOW_KEY"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_envelope_from: str = ""
    smtp_timeout_seconds: int = 15
    mail_frontend_base_url: str = ""
    keycloak_issuer: str = "https://auth.shopnoltd.dpdns.org/realms/shopnoltd"
    keycloak_client_id: str = "shopnoltd-web"
    keycloak_audience: str = "mail-service"

    @property
    def cors_origins_list(self):
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cors_origin_regex(self) -> str:
        return r"^https://([a-z0-9-]+\.)*shopnoltd\.dpdns\.org$"


settings = Settings()
