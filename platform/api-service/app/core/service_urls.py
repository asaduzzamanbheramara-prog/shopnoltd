"""Resolve service endpoints for the current runtime.

Cloud deployments must use explicit service URLs. Kubernetes DNS is used only
when the process is actually running inside Kubernetes.
"""
import os
from urllib.parse import urlsplit


DEFAULTS = {
    "auth": "http://oauth-service.shopno-identity.svc.cluster.local:80",
    "payment": "http://payment-service.shopno-payments.svc.cluster.local:80",
    "billing": "http://billing-engine.shopno-payments.svc.cluster.local:80",
    "exchange": "http://exchange-service.shopno-payments.svc.cluster.local:80",
    "social": "http://social-service.shopno-platform.svc.cluster.local:80",
    "messaging": "http://messaging-service.shopno-platform.svc.cluster.local:80",
    "notification": "http://notification-service.shopno-platform.svc.cluster.local:80",
    "storage": "http://storage-service.shopno-platform.svc.cluster.local:80",
    "ai": "http://ai-platform.shopno-platform.svc.cluster.local:80",
    "analytics": "http://analytics-service.shopno-platform.svc.cluster.local:80",
    "ads": "http://ad-service.shopno-platform.svc.cluster.local:8080",
    "domain": "http://domain-service.shopno-platform.svc.cluster.local:80",
    "free_domain": "http://freedomain-service.shopno-platform.svc.cluster.local:80",
    "meet": "http://meet-service.shopno-platform.svc.cluster.local:80",
    "live": "http://live-service.shopno-platform.svc.cluster.local:80",
}


ENV_KEYS = {
    "auth": ("OAUTH_SERVICE_URL", "SHOPNOLTD_OAUTH_SERVICE_URL"),
    "payment": ("PAYMENT_SERVICE_URL", "SHOPNOLTD_PAYMENT_SERVICE_URL"),
    "billing": ("BILLING_SERVICE_URL", "SHOPNOLTD_BILLING_SERVICE_URL"),
    "exchange": ("EXCHANGE_SERVICE_URL", "SHOPNOLTD_EXCHANGE_SERVICE_URL"),
    "social": ("SOCIAL_SERVICE_URL", "SHOPNOLTD_SOCIAL_SERVICE_URL"),
    "messaging": ("MESSAGING_SERVICE_URL", "SHOPNOLTD_MESSAGING_SERVICE_URL"),
    "notification": ("NOTIFICATION_SERVICE_URL", "SHOPNOLTD_NOTIFICATION_SERVICE_URL"),
    "storage": ("STORAGE_SERVICE_URL", "SHOPNOLTD_STORAGE_SERVICE_URL"),
    "ai": ("SHOPNOLTD_AI_PLATFORM_URL", "AI_PLATFORM_URL", "AI_SERVICE_URL"),
    "analytics": ("ANALYTICS_SERVICE_URL", "SHOPNOLTD_ANALYTICS_SERVICE_URL"),
    "ads": ("AD_SERVICE_URL", "SHOPNOLTD_AD_SERVICE_URL"),
    "domain": ("DOMAIN_SERVICE_URL", "SHOPNOLTD_DOMAIN_SERVICE_URL"),
    "free_domain": ("FREE_DOMAIN_SERVICE_URL", "SHOPNOLTD_FREE_DOMAIN_SERVICE_URL"),
    "meet": ("MEET_SERVICE_URL", "SHOPNOLTD_MEET_SERVICE_URL"),
    "live": ("LIVE_SERVICE_URL", "SHOPNOLTD_LIVE_SERVICE_URL"),
}


def _cloud_runtime_enabled() -> bool:
    """Read the deployment-mode flag without treating non-empty 'false' as true."""
    return (os.getenv("CLOUD_RUNTIME") or "").strip().lower() in {"1", "true", "yes", "on"}


def _normalize_endpoint(value: str) -> str:
    """Make a configured host URL-safe without changing explicit schemes.

    Internal Kubernetes service names use HTTP. Other scheme-less service hosts
    use HTTPS. Unsupported schemes and malformed host strings fail closed.
    """
    value = value.strip().rstrip("/")
    if not value:
        return ""
    if "://" not in value:
        scheme = "http" if ".svc.cluster.local" in value or value.endswith(".svc") else "https"
        value = f"{scheme}://{value}"
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        return ""
    return value


def service_url(name: str) -> str:
    """Return a normalized configured URL or a safe in-cluster default."""
    for key in ENV_KEYS.get(name, ()):
        value = (os.getenv(key) or "").strip()
        if value:
            return _normalize_endpoint(value)
    # Some managed container platforms expose Kubernetes service variables even
    # though the app is not attached to the user's Kubernetes service network.
    # CLOUD_RUNTIME is authoritative: never send cloud traffic to PC-1/K3s DNS.
    if os.getenv("KUBERNETES_SERVICE_HOST") and not _cloud_runtime_enabled():
        return DEFAULTS.get(name, "")
    return ""
