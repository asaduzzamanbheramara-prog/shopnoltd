"""Explicit policy for application-startup schema mutation."""
import os


def startup_schema_sync_enabled() -> bool:
    """Preserve in-cluster legacy behavior; external DB DDL needs explicit opt-in."""
    if os.getenv("KUBERNETES_SERVICE_HOST"):
        return True
    return os.getenv("SHOPNOLTD_ALLOW_STARTUP_SCHEMA_SYNC", "").strip().lower() in {
        "1", "true", "yes",
    }
