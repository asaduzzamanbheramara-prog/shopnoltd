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

    def test_token_claims_fail_closed_on_wrong_issuer_client_or_expiry(self):
        self.assertIn("def verify_audit_token_claims(", self.source)
        self.assertIn('claims.get("iss") != expected_issuer', self.source)
        self.assertIn('claims.get("azp") != expected_client_id', self.source)
        self.assertIn('int(claims.get("exp", 0)) <= int(time.time())', self.source)

    def test_exact_read_only_role_set_and_admin_role_denylist(self):
        self.assertIn('expected_roles = {"view-users", "query-users", "view-realm"}', self.source)
        self.assertIn('set(actual_roles) != expected_roles', self.source)
        for forbidden_role in ("realm-admin", "manage-realm", "manage-users", "manage-clients", "impersonation"):
            with self.subTest(forbidden_role=forbidden_role):
                self.assertIn(f'"{forbidden_role}"', self.source)

    def test_discovery_probe_uses_configured_realm(self):
        self.assertIn('realm_for_probe="${KEYCLOAK_REALM:-shopnoltd}"', self.source)
        self.assertIn('"/realms/${realm_for_probe}/.well-known/openid-configuration"', self.source)


if __name__ == "__main__":
    unittest.main()
