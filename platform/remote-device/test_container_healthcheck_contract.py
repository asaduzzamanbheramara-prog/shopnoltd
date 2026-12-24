"""Static regression checks for API container health-check budgets."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SERVICES = (
    "gateway",
    "payment-service",
    "storage-service",
    "oauth-service",
    "domain-service",
    "auth-service",
)


class ContainerHealthcheckContractTests(unittest.TestCase):
    def test_api_services_use_contention_tolerant_healthchecks(self):
        for service in SERVICES:
            with self.subTest(service=service):
                dockerfile = (ROOT / "platform" / service / "Dockerfile").read_text(encoding="utf-8")
                self.assertIn("--interval=45s", dockerfile)
                self.assertIn("--timeout=15s", dockerfile)
                self.assertIn("--start-period=60s", dockerfile)
                self.assertIn("--retries=5", dockerfile)
                self.assertIn("http://127.0.0.1:8080/healthz", dockerfile)


if __name__ == "__main__":
    unittest.main()
