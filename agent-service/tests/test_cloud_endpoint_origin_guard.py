"""Cloud Agent must reject endpoints that can route back to PC-1."""

import pytest

from main import _validate_cloud_endpoint


@pytest.mark.parametrize(
    "url",
    [
        "https://devices.shopnoltd.dpdns.org",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://192.168.1.10:8080",
        "http://service.default.svc.cluster.local:8080",
        "https://service.internal",
    ],
)
def test_rejects_pc1_tunnel_and_private_endpoints(url):
    with pytest.raises(RuntimeError):
        _validate_cloud_endpoint("ENDPOINT", url)


@pytest.mark.parametrize(
    "url",
    [
        "https://api.example.com",
        "https://storage.example.net/v1",
    ],
)
def test_accepts_public_cloud_endpoints(url):
    _validate_cloud_endpoint("ENDPOINT", url)
