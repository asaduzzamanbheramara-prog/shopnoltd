"""Environment-aware upstream URL resolution for cloud and Kubernetes runtimes."""
import os


def service_url(env_name: str, kubernetes_default: str) -> str:
    """Accept HTTPS external origins; use cluster DNS only inside Kubernetes."""
    configured = os.getenv(env_name, "").strip().rstrip("/")
    if configured:
        return configured if configured.lower().startswith("https://") else ""
    if os.getenv("KUBERNETES_SERVICE_HOST"):
        return kubernetes_default
    return ""
