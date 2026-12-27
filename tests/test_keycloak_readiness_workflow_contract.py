"""Static security contract for the scheduled Keycloak readiness audit."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "all-user-keycloak-readiness.yml"


class KeycloakReadinessWorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = WORKFLOW.read_text(encoding="utf-8")

    def test_workflow_is_described_as_read_only(self):
        self.assertIn("All-user Keycloak read-only readiness audit", self.source)
        self.assertIn("Read-only audit of every Keycloak account", self.source)

    def test_consumes_existing_secret_and_fails_closed(self):
        self.assertIn('audit_secret_name = "shopnoltd-keycloak-audit-client"', self.source)
        self.assertIn('"get", "secret", audit_secret_name, "-o", "json"', self.source)
        self.assertIn('encoded.get("client-id", "")', self.source)
        self.assertIn('encoded.get("client-secret", "")', self.source)
        self.assertIn("operator provisioning is required", self.source)

    def test_operator_provisioning_is_documented_separately(self):
        docs = (ROOT / "docs" / "AUTHENTICATION-AUTOMATION.md").read_text(encoding="utf-8")
        self.assertIn("strictly read-only and does not use the Keycloak bootstrap credential", docs)
        self.assertIn("Initial provisioning, permission review, and secret rotation are separate operator-controlled changes", docs)

    def test_no_admin_password_or_master_realm_fallback(self):
        for forbidden in ("KEYCLOAK_ADMIN_PASSWORD", "KEYCLOAK_ADMIN_USER", "admin-cli", "/realms/master/", "get_admin_token"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.source)

    def test_no_keycloak_provisioning_or_secret_mutation(self):
        for forbidden in ("ensure_audit_client", "/clients?", "/role-mappings/", "/client-secret", "kubectl apply", '"apply"'):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.source)

    def test_audit_uses_existing_client_credentials(self):
        self.assertIn('"grant_type": "client_credentials"', self.source)
        self.assertIn("client_id, client_secret = get_audit_credentials()", self.source)
        self.assertIn("token = get_audit_token(client_id, client_secret)", self.source)


if __name__ == "__main__":
    unittest.main()
