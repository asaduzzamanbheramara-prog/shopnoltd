import json
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient


class HealthReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app_platform.api.main as main

        cls.main = main

    def test_health_is_liveness_and_does_not_probe_database(self):
        with patch.object(self.main, "state_store") as store:
            store.enabled = True
            store.health.side_effect = AssertionError("liveness must not query PostgreSQL")

            payload = self.main.health()

        self.assertEqual(payload["status"], "alive")
        self.assertEqual(payload["service"], "shopnoltd-platform")
        self.assertTrue(payload["persistence_configured"])

    def test_readyz_returns_200_when_postgres_is_healthy(self):
        with patch.object(self.main, "state_store") as store:
            store.health.return_value = "postgres"

            response = self.main.readyz()

        self.assertIsInstance(response, dict)
        self.assertEqual(response["status"], "ready")
        self.assertEqual(response["persistence"], "postgres")

    def test_readyz_returns_503_when_database_is_unavailable(self):
        with patch.object(self.main, "state_store") as store:
            store.health.return_value = "unavailable"

            response = self.main.readyz()

        self.assertEqual(response.status_code, 503)
        payload = json.loads(response.body)
        self.assertEqual(payload["status"], "not_ready")
        self.assertEqual(payload["persistence"], "unavailable")

    def test_readyz_returns_503_when_only_memory_mode_is_configured(self):
        with patch.object(self.main, "state_store") as store:
            store.health.return_value = "memory"

            response = self.main.readyz()

        self.assertEqual(response.status_code, 503)
        payload = json.loads(response.body)
        self.assertEqual(payload["status"], "not_ready")
        self.assertEqual(payload["persistence"], "memory")

    def test_probe_responses_do_not_expose_connection_details(self):
        with patch.object(self.main, "state_store") as store:
            store.enabled = True
            store.health.return_value = "unavailable"
            live = self.main.health()
            ready = self.main.readyz()

        combined = json.dumps(live) + ready.body.decode("utf-8")
        for forbidden in ("DATABASE_URL", "postgresql://", "password", "hostname"):
            self.assertNotIn(forbidden, combined.lower())


    def test_http_health_route_returns_200_when_database_is_unavailable(self):
        with patch.object(self.main, "state_store") as store:
            store.enabled = True
            store.health.return_value = "unavailable"
            store.load.side_effect = AssertionError("health must bypass persistence middleware")
            with TestClient(self.main.app) as client:
                response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "alive")
        store.load.assert_not_called()

    def test_http_readyz_route_returns_503_when_database_is_unavailable(self):
        with patch.object(self.main, "state_store") as store:
            store.enabled = True
            store.health.return_value = "unavailable"
            store.load.side_effect = AssertionError("readyz must bypass persistence middleware")
            with TestClient(self.main.app) as client:
                response = client.get("/readyz")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "not_ready")
        self.assertEqual(response.json()["persistence"], "unavailable")

    def test_database_identity_is_admin_protected_and_redacts_connection_details(self):
        with patch.object(self.main, "state_store") as store:
            store.enabled = True
            store.identity.return_value = {"database": "shopnoltd_db", "state_table_exists": True}
            store.load.side_effect = AssertionError("identity probe must not load application state")
            with patch.object(self.main, "verify_admin_token") as verify_admin:
                with TestClient(self.main.app) as client:
                    denied = client.get("/api/admin/database-identity")
                    allowed = client.get(
                        "/api/admin/database-identity",
                        headers={"Authorization": "Bearer test-admin-token"},
                    )

        verify_admin.assert_called_once_with("test-admin-token")

        self.assertEqual(denied.status_code, 401)
        self.assertEqual(allowed.status_code, 200)
        payload = allowed.json()
        self.assertEqual(payload["database"], "shopnoltd_db")
        self.assertTrue(payload["state_table_exists"])
        serialized = json.dumps(payload).lower()
        for forbidden in ("database_url", "postgresql://", "password", "hostname", "user_id"):
            self.assertNotIn(forbidden, serialized)
        store.load.assert_not_called()

    def test_database_identity_rejects_non_admin_role_before_database_probe(self):
        with patch.object(self.main, "state_store") as store:
            store.enabled = True
            store.identity.side_effect = AssertionError("unauthorized request must not probe database")
            with patch.object(
                self.main,
                "verify_admin_token",
                side_effect=HTTPException(status_code=403, detail="Administrator role required"),
            ):
                with TestClient(self.main.app) as client:
                    response = client.get(
                        "/api/admin/database-identity",
                        headers={"Authorization": "Bearer non-admin-token"},
                    )

        self.assertEqual(response.status_code, 403)
        store.identity.assert_not_called()
if __name__ == "__main__":
    unittest.main()
