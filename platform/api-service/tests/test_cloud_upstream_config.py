import asyncio

import pytest
from fastapi import HTTPException

from app.api import admin_proxy, direct_payment_proxy, domain_proxy, freedomain_proxy, payment_account_proxy, v1
from app.core.upstreams import service_url
from app.core.schema_policy import startup_schema_sync_enabled


def test_versioned_api_upstream_uses_explicit_cloud_urls(monkeypatch):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.setenv("SHOPNOLTD_PAYMENT_SERVICE_URL", "https://payments.example/")
    monkeypatch.setenv("SHOPNOLTD_OAUTH_SERVICE_URL", "https://identity.example/")
    assert v1._service_url("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment.internal") == "https://payments.example"
    monkeypatch.setenv("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payments.example")
    assert v1._service_url("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment.internal") == ""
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
    monkeypatch.setenv(env_name, "http://domains.example")
    assert module._service_url() == ""
    monkeypatch.delenv(env_name)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert module._service_url() == default


def test_unconfigured_versioned_api_upstream_returns_503():
    with pytest.raises(HTTPException) as raised:
        asyncio.run(v1.call("GET", "", "user-token"))
    assert raised.value.status_code == 503

@pytest.mark.parametrize(
    ("env_name", "default"),
    [
        ("SHOPNOLTD_SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_MESSAGING_SERVICE_URL", "http://messaging-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_MEET_SERVICE_URL", "http://meet-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_LIVE_SERVICE_URL", "http://live-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_EXCHANGE_SERVICE_URL", "http://exchange-service.shopno-payments.svc.cluster.local:80"),
        ("SHOPNOLTD_NOTIFICATION_SERVICE_URL", "http://notification-service.shopno-platform.svc.cluster.local:80"),
    ],
)
def test_additional_upstreams_are_cloud_configurable_and_fail_closed(monkeypatch, env_name, default):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv(env_name, raising=False)
    assert v1._service_url(env_name, default) == ""
    monkeypatch.setenv(env_name, "https://cloud.example/base/")
    assert v1._service_url(env_name, default) == "https://cloud.example/base"
    monkeypatch.delenv(env_name)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert v1._service_url(env_name, default) == default

@pytest.mark.parametrize(
    ("module", "env_name", "default"),
    [
        (direct_payment_proxy, "SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80"),
        (payment_account_proxy, "SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80"),
    ],
)
def test_payment_facades_require_https_cloud_url(monkeypatch, module, env_name, default):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv(env_name, raising=False)
    assert module._service_url() == ""
    monkeypatch.setenv(env_name, "https://payments.example/")
    assert module._service_url() == "https://payments.example"
    monkeypatch.setenv(env_name, "http://payments.example")
    assert module._service_url() == ""
    monkeypatch.delenv(env_name)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert module._service_url() == default


@pytest.mark.parametrize(
    ("env_name", "default"),
    [
        ("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80"),
        ("SHOPNOLTD_SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_OAUTH_SERVICE_URL", "http://oauth-service.shopno-identity.svc.cluster.local:80"),
    ],
)
def test_admin_facade_upstreams_require_https_cloud_urls(monkeypatch, env_name, default):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv(env_name, raising=False)
    assert admin_proxy._service_url(env_name, default) == ""
    monkeypatch.setenv(env_name, "https://service.example/")
    assert admin_proxy._service_url(env_name, default) == "https://service.example"
    monkeypatch.setenv(env_name, "http://service.example")
    assert admin_proxy._service_url(env_name, default) == ""
    monkeypatch.delenv(env_name)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert admin_proxy._service_url(env_name, default) == default

@pytest.mark.parametrize(
    ("env_name", "default"),
    [
        ("SHOPNOLTD_STORAGE_SERVICE_URL", "http://storage-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_AD_SERVICE_URL", "http://ad-service.shopno-platform.svc.cluster.local:8080"),
        ("SHOPNOLTD_ANALYTICS_SERVICE_URL", "http://analytics-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_AI_SERVICE_URL", "http://ai-platform.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_SOCIAL_SERVICE_URL", "http://social-service.shopno-platform.svc.cluster.local:80"),
        ("SHOPNOLTD_PAYMENT_SERVICE_URL", "http://payment-service.shopno-payments.svc.cluster.local:80"),
        ("SHOPNOLTD_BILLING_SERVICE_URL", "http://billing-engine.shopno-payments.svc.cluster.local:80"),
    ],
)
def test_shared_cloud_upstream_resolver_requires_https_outside_kubernetes(monkeypatch, env_name, default):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv(env_name, raising=False)
    assert service_url(env_name, default) == ""
    monkeypatch.setenv(env_name, "https://cloud.example/base/")
    assert service_url(env_name, default) == "https://cloud.example/base"
    monkeypatch.setenv(env_name, "http://cloud.example")
    assert service_url(env_name, default) == ""
    monkeypatch.delenv(env_name)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert service_url(env_name, default) == default

def test_external_startup_schema_sync_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.delenv("SHOPNOLTD_ALLOW_STARTUP_SCHEMA_SYNC", raising=False)
    assert startup_schema_sync_enabled() is False
    monkeypatch.setenv("SHOPNOLTD_ALLOW_STARTUP_SCHEMA_SYNC", "true")
    assert startup_schema_sync_enabled() is True


def test_kubernetes_keeps_legacy_startup_schema_sync(monkeypatch):
    monkeypatch.delenv("SHOPNOLTD_ALLOW_STARTUP_SCHEMA_SYNC", raising=False)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert startup_schema_sync_enabled() is True
