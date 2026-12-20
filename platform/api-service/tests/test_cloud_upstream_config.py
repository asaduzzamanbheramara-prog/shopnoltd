import asyncio

import pytest
from fastapi import HTTPException

from app.api import domain_proxy, freedomain_proxy, v1


def test_versioned_api_upstream_uses_explicit_cloud_urls(monkeypatch):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.setenv("SHOPNOLTD_PAYMENT_SERVICE_URL", "https://payments.example/")
    monkeypatch.setenv("SHOPNOLTD_OAUTH_SERVICE_URL", "https://identity.example/")
    assert v1._service_url("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment.internal") == "https://payments.example"
    assert v1._service_url("SHOPNOLTD_OAUTH_SERVICE_URL", "http://oauth.internal") == "https://identity.example"


def test_versioned_api_upstream_keeps_kubernetes_default(monkeypatch):
    monkeypatch.delenv("SHOPNOLTD_PAYMENT_SERVICE_URL", raising=False)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert v1._service_url("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment.internal") == "http://payment.internal"


def test_versioned_api_upstream_has_no_implicit_cloud_fallback(monkeypatch):
    monkeypatch.delenv("SHOPNOLTD_PAYMENT_SERVICE_URL", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    assert v1._service_url("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment.internal") == ""


@pytest.mark.parametrize(
    ("module", "env_name", "default"),
    [
        (domain_proxy, "SHOPNOLTD_DOMAIN_SERVICE_URL", "http://domain-service.shopno-platform.svc.cluster.local:80"),
        (freedomain_proxy, "SHOPNOLTD_FREEDOMAIN_SERVICE_URL", "http://freedomain-service.shopno-platform.svc.cluster.local:80"),
    ],
)
def test_domain_upstreams_require_explicit_cloud_configuration(monkeypatch, module, env_name, default):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv(env_name, raising=False)
    assert module._service_url() == ""
    monkeypatch.setenv(env_name, "https://domains.example/")
    assert module._service_url() == "https://domains.example"
    monkeypatch.delenv(env_name)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert module._service_url() == default


def test_unconfigured_versioned_api_upstream_returns_503():
    with pytest.raises(HTTPException) as raised:
        asyncio.run(v1.call("GET", "", "user-token"))
    assert raised.value.status_code == 503
