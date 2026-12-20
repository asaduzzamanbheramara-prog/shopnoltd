"""
Registry of internal service URLs the gateway fronts with Traefik.

Kubernetes defaults are retained for the current cluster. During cloud migration,
each independently deployed upstream can be overridden with its existing
SHOPNOLTD_*_SERVICE_URL environment variable. Never put credentials in these
URLs; use Render's private environment configuration for any separate secrets.
"""

import os
from urllib.parse import urlsplit


def _svc(name: str, namespace: str, port: int = 80) -> str:
    return f"http://{name}.{namespace}.svc.cluster.local:{port}"


# Service key -> (Kubernetes fallback, cloud environment variable).
_SERVICE_TARGETS = {
    "auth": (_svc("auth-service", "shopno-identity"), "SHOPNOLTD_OAUTH_SERVICE_URL"),
    "payment": (_svc("payment-service", "shopno-payments"), "SHOPNOLTD_PAYMENT_SERVICE_URL"),
    "exchange": (_svc("exchange-service", "shopno-payments"), "SHOPNOLTD_EXCHANGE_SERVICE_URL"),
    "domain": (_svc("domain-service", "shopno-platform"), "SHOPNOLTD_DOMAIN_SERVICE_URL"),
    "notification": (_svc("notification-service", "shopno-platform"), "SHOPNOLTD_NOTIFICATION_SERVICE_URL"),
    "storage": (_svc("storage-service", "shopno-platform"), "SHOPNOLTD_STORAGE_SERVICE_URL"),
    "analytics": (_svc("analytics-service", "shopno-platform"), "SHOPNOLTD_ANALYTICS_SERVICE_URL"),
    "api": (_svc("api-service", "shopno-platform"), None),
}


def _target(fallback: str, env_name: str | None) -> str:
    override = os.getenv(env_name, "").strip() if env_name else ""
    if not override:
        return fallback

    parsed = urlsplit(override)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError(
            f"{env_name} must be an HTTPS origin/base URL without embedded credentials"
        )
    return override.rstrip("/")


SERVICES = {
    service: _target(fallback, env_name)
    for service, (fallback, env_name) in _SERVICE_TARGETS.items()
}
