"""Cloud Agent must reject endpoints that can route back to PC-1."""

import unittest

from main import _validate_cloud_endpoint


class CloudEndpointOriginGuardTests(unittest.TestCase):
    def test_rejects_pc1_tunnel_and_private_endpoints(self):
        urls = [
            "https://devices.shopnoltd.dpdns.org",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
            "http://192.168.1.10:8080",
            "http://service.default.svc.cluster.local:8080",
            "https://service.internal",
        ]
        for url in urls:
            with self.subTest(url=url):
                with self.assertRaises(RuntimeError):
                    _validate_cloud_endpoint("ENDPOINT", url)

    def test_rejects_pc1_device_api_and_jwks_endpoints(self):
        urls = [
            "https://devices.shopnoltd.dpdns.org/api/devices",
            "https://auth.shopnoltd.dpdns.org/realms/shopnoltd/protocol/openid-connect/certs",
            "https://admin.shopnoltd.dpdns.org",
        ]
        for url in urls:
            with self.subTest(url=url):
                with self.assertRaises(RuntimeError):
                    _validate_cloud_endpoint("DEVICE_API_URL", url)

    def test_accepts_public_cloud_endpoints(self):
        urls = [
            "https://api.example.com",
            "https://storage.example.net/v1",
        ]
        for url in urls:
            with self.subTest(url=url):
                _validate_cloud_endpoint("ENDPOINT", url)


if __name__ == "__main__":
    unittest.main()
