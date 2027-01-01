"""Configuration loaded from env."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "shopnoltd-payment-service"
    env: str = "production"
    version: str = "0.1.0"
    database_url: str = (
        "postgresql+asyncpg://shopno:shopno@postgres.shopno-data.svc.cluster.local:5432/payments"
    )
    redis_url: str = "redis://redis.shopno-data.svc.cluster.local:6379/0"
    cors_origins: str = "https://*.shopnoltd.dpdns.org"
    keycloak_issuer: str = "https://auth.shopnoltd.dpdns.org/realms/shopnoltd"
    keycloak_jwks_url: str | None = None
    keycloak_audience: str = "payment-service"
    keycloak_web_audience: str = "api-service"
    jwt_audience: str = "shopnoltd"
    internal_api_key: str = ""
    affiliate_internal_api_key: str = ""
    work_escrow_internal_api_key: str = ""
    ai_billing_internal_api_key: str = ""
    ai_billing_internal_api_key: str = ""
    exchange_service_url: str = "http://exchange-service.shopno-payments.svc.cluster.local:80"
    billing_engine_url: str = "http://billing-engine.shopno-payments.svc.cluster.local:80"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    paypal_client_id: str = ""
    paypal_secret: str = ""
    paypal_webhook_id: str = ""
    paypal_mode: str = "sandbox"
    payoneer_program_id: str = ""
    payoneer_api_username: str = ""
    payoneer_api_password: str = ""
    payoneer_sandbox: bool = True
    binance_pay_key: str = ""
    binance_pay_secret: str = ""
    payeer_account: str = ""
    payeer_api_key: str = ""
    bkash_app_key: str = ""
    bkash_app_secret: str = ""
    bkash_username: str = ""
    bkash_password: str = ""
    nagad_merchant_id: str = ""
    nagad_merchant_key: str = ""
    nagad_merchant_private_key: str = ""
    nagad_pg_public_key: str = ""
    nagad_sandbox: bool = True
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    sslcommerz_store_id: str = ""
    sslcommerz_store_password: str = ""
    sslcommerz_sandbox: bool = True
    sslcommerz_ipn_url: str = "https://payment-service.shopnoltd.dpdns.org/api/v1/webhooks/sslcommerz"
    moneybag_api_key: str = ""
    moneybag_webhook_secret: str = ""
    moneybag_mode: str = "sandbox"
    moneybag_webhook_tolerance_seconds: int = 300
    moneybag_webhook_url: str = "https://payment-service.shopnoltd.dpdns.org/api/v1/webhooks/moneybag"
    # Self-hosted Shopnoltd-branded Bangladesh payment adapter.
    profess0rpay_api_url: str = ""
    profess0rpay_api_key: str = ""
    profess0rpay_webhook_secret: str = ""
    profess0rpay_webhook_tolerance_seconds: int = 300
    profess0rpay_webhook_url: str = "https://payment-service.shopnoltd.dpdns.org/api/v1/webhooks/shopnoltd_pay"
    base_callback_url: str = "https://payment-service.shopnoltd.dpdns.org"
    customer_return_url_base: str = "https://shopnoltd.dpdns.org"
    rocket_merchant_id: str = ""
    rocket_merchant_key: str = ""
    direct_payment_feed_enabled: bool = False
    direct_payment_feed_secret: str = ""
    direct_payment_feed_max_skew_seconds: int = 300
    admin_approval_required: bool = True
    min_deposit: float = 1.0
    max_deposit: float = 100000.0
    min_withdrawal: float = 5.0
    max_withdrawal: float = 50000.0
    platform_fee_pct: float = 1.5

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
