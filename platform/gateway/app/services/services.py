"""
Registry of internal service URLs the gateway fronts with Traefik.

Keep these addresses aligned with the Kubernetes Service manifests. Kubernetes
Service DNS uses the Service's actual namespace and exposed port (not the
container targetPort). Only services with a checked Service manifest belong
here; add a route only after its Service manifest exists.
"""


def _svc(name: str, namespace: str, port: int = 80) -> str:
    return f"http://{name}.{namespace}.svc.cluster.local:{port}"


SERVICES = {
    # k8s/services/auth-service/service.yaml
    "auth": _svc("auth-service", "shopno-identity"),
    # k8s/services/payment-service/service.yaml
    "payment": _svc("payment-service", "shopno-payments"),
    # k8s/services/exchange-service/service.yaml
    "exchange": _svc("exchange-service", "shopno-payments"),
    # k8s/services/domain-service/service.yaml
    "domain": _svc("domain-service", "shopno-platform"),
    # k8s/services/notification-service/service.yaml
    "notification": _svc("notification-service", "shopno-platform"),
    # k8s/services/storage-service/service.yaml
    "storage": _svc("storage-service", "shopno-platform"),
    # k8s/services/analytics-service/service.yaml
    "analytics": _svc("analytics-service", "shopno-platform"),
    # k8s/services/api-service/service.yaml
    "api": _svc("api-service", "shopno-platform"),
}
