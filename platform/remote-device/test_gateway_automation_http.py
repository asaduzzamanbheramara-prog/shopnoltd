"""HTTP-level regression tests for owner-scoped, heartbeat-gated automation routes.

The app is imported from the real Gateway source, while identity and Registry
transport are replaced with deterministic in-process fakes. No network,
credentials, Kubernetes, or production data are used.
"""
import importlib.util
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parent
GATEWAY_PATH = ROOT / "gateway" / "app.py"
SPEC = importlib.util.spec_from_file_location("shopnoltd_gateway_http_test_app", GATEWAY_PATH)
GATEWAY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATEWAY)


class GatewayAutomationHttpTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.device = {
            "id": "ci-device-1234567890",
            "owner_id": "ci-owner",
            "platform": "windows",
            "executor_enabled": True,
            "status": "online",
            "executor_last_seen": self.now.isoformat(),
        }
        self.registry_calls = []
        self.job = {
            "id": "ci-job-1234567890",
            "device_id": self.device["id"],
            "status": "queued",
            "operation": "system.info",
        }

        async def verify_user(_request):
            return {"subject": "ci-owner", "is_platform_admin": False}

        async def registry_control_request(method, path, body=None, parse_json=False):
            self.registry_calls.append((method, path, body, parse_json))
            if method == "GET" and path == "/api/devices":
                return [dict(self.device)]
            if method == "POST" and path == "/api/control/jobs":
                payload = json.loads(body.decode("utf-8"))
                self.job = {
                    "id": "ci-job-1234567890",
                    "device_id": payload["device_id"],
                    "created_by": payload["created_by"],
                    "operation": payload["operation"],
                    "status": "queued",
                }
                return dict(self.job)
            if method == "GET" and path.startswith("/api/control/jobs/"):
                return dict(self.job)
            raise AssertionError(f"unexpected Registry request: {method} {path}")

        self.verify_user_patch = patch.object(GATEWAY, "verify_user", new=verify_user)
        self.registry_patch = patch.object(
            GATEWAY, "registry_control_request", new=registry_control_request
        )
        self.verify_user_patch.start()
        self.registry_patch.start()
        self.addCleanup(self.verify_user_patch.stop)
        self.addCleanup(self.registry_patch.stop)
        self.client = TestClient(GATEWAY.app)
        self.headers = {"Authorization": "Bearer ci-test-token"}

    def post_job(self):
        return self.client.post(
            f"/api/devices/{self.device['id']}/automation/jobs",
            headers=self.headers,
            json={"operation": "system.info"},
        )

    def get_job(self):
        return self.client.get(
            f"/api/devices/{self.device['id']}/automation/jobs/{self.job['id']}",
            headers=self.headers,
        )

    def assert_no_job_registry_access(self):
        self.assertFalse(
            any(path.startswith("/api/control/jobs") for _, path, _, _ in self.registry_calls),
            self.registry_calls,
        )

    def test_fresh_owned_executor_can_create_read_only_job(self):
        response = self.post_job()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["device_id"], self.device["id"])
        self.assertEqual(response.json()["created_by"], "ci-owner")
        self.assertEqual(response.json()["operation"], "system.info")
        self.assertTrue(
            any(method == "POST" and path == "/api/control/jobs"
                for method, path, _, _ in self.registry_calls)
        )

    def test_stale_executor_cannot_create_or_retrieve_jobs(self):
        self.device["executor_last_seen"] = (
            self.now - timedelta(seconds=121)
        ).isoformat()
        create = self.post_job()
        self.assertEqual(create.status_code, 409, create.text)
        self.assert_no_job_registry_access()

        self.registry_calls.clear()
        retrieve = self.get_job()
        self.assertEqual(retrieve.status_code, 409, retrieve.text)
        self.assert_no_job_registry_access()

    def test_future_executor_heartbeat_beyond_clock_skew_is_rejected(self):
        self.device["executor_last_seen"] = (
            self.now + timedelta(seconds=31)
        ).isoformat()
        response = self.post_job()
        self.assertEqual(response.status_code, 409, response.text)
        self.assert_no_job_registry_access()

    def test_offline_or_disabled_executor_cannot_access_jobs(self):
        for field, value in (("status", "offline"), ("executor_enabled", False)):
            with self.subTest(field=field):
                self.registry_calls.clear()
                self.device[field] = value
                response = self.post_job()
                self.assertEqual(response.status_code, 409, response.text)
                self.assert_no_job_registry_access()
                self.device[field] = "online" if field == "status" else True

    def test_unsupported_platform_cannot_access_jobs(self):
        self.device["platform"] = "android"
        response = self.post_job()
        self.assertEqual(response.status_code, 409, response.text)
        self.assert_no_job_registry_access()

    def test_non_owner_cannot_create_or_retrieve_jobs(self):
        async def other_user(_request):
            return {"subject": "someone-else", "is_platform_admin": False}

        with patch.object(GATEWAY, "verify_user", new=other_user):
            create = self.post_job()
            self.assertEqual(create.status_code, 404, create.text)
            self.assert_no_job_registry_access()

            self.registry_calls.clear()
            retrieve = self.get_job()
            self.assertEqual(retrieve.status_code, 404, retrieve.text)
            self.assert_no_job_registry_access()

    def test_job_retrieval_is_bound_to_requested_device(self):
        self.job["device_id"] = "different-device-123456"
        response = self.get_job()
        self.assertEqual(response.status_code, 404, response.text)
        self.assertTrue(
            any(method == "GET" and path.startswith("/api/control/jobs/")
                for method, path, _, _ in self.registry_calls)
        )


if __name__ == "__main__":
    unittest.main()
