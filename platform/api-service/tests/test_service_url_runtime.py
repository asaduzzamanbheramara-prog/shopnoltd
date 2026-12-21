"""Service URL resolution must not leak Kubernetes defaults into cloud runtime."""
import pytest

from app.core.service_urls import DEFAULTS, service_url


@pytest.mark.parametrize("flag", ["1", "true", "TRUE", "yes", "on"])
def test_cloud_runtime_never_uses_kubernetes_fallback(monkeypatch, flag):
    monkeypatch.setenv("CLOUD_RUNTIME", flag)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    monkeypatch.delenv("PAYMENT_SERVICE_URL", raising=False)
    monkeypatch.delenv("SHOPNOLTD_PAYMENT_SERVICE_URL", raising=False)

    assert service_url("payment") == ""


def test_explicit_cloud_endpoint_wins_over_kubernetes_environment(monkeypatch):
    monkeypatch.setenv("CLOUD_RUNTIME", "true")
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    monkeypatch.setenv("PAYMENT_SERVICE_URL", "https://payments.example.net/")

    assert service_url("payment") == "https://payments.example.net"


def test_local_kubernetes_runtime_keeps_cluster_fallback(monkeypatch):
    monkeypatch.delenv("CLOUD_RUNTIME", raising=False)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    monkeypatch.delenv("PAYMENT_SERVICE_URL", raising=False)
    monkeypatch.delenv("SHOPNOLTD_PAYMENT_SERVICE_URL", raising=False)

    assert service_url("payment") == DEFAULTS["payment"]


def test_non_kubernetes_runtime_has_no_guessed_endpoint(monkeypatch):
    monkeypatch.delenv("CLOUD_RUNTIME", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv("PAYMENT_SERVICE_URL", raising=False)
    monkeypatch.delenv("SHOPNOLTD_PAYMENT_SERVICE_URL", raising=False)

    assert service_url("payment") == ""
