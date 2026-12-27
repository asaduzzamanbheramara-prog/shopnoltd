"""Static security contract for the scheduled Keycloak readiness audit."""
from pathlib import Path
import base64
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "platform" / "keycloak"))
from shopnoltd_audit_token_policy import verify_audit_token_claims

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
        self.assertIn("from shopnoltd_audit_token_policy import verify_audit_token_claims", self.source)
        self.assertIn("KEYCLOAK_EXPECTED_ISSUER", self.source)
        self.assertIn("verify_audit_token_claims(token, client_id, expected_issuer)", self.source)

    def test_exact_read_only_role_set_and_admin_role_denylist(self):
        policy = (ROOT / "platform" / "keycloak" / "shopnoltd_audit_token_policy.py").read_text(encoding="utf-8")
        self.assertIn('APPROVED_REALM_MANAGEMENT_ROLES = frozenset({"view-users", "query-users", "view-realm"})', policy)
        self.assertIn("set(actual_roles) != APPROVED_REALM_MANAGEMENT_ROLES", policy)
        for forbidden_role in ("realm-admin", "manage-realm", "manage-users", "manage-clients", "impersonation"):
            with self.subTest(forbidden_role=forbidden_role):
                self.assertIn(f'"{forbidden_role}"', policy)

    def test_discovery_probe_uses_configured_realm(self):
        self.assertIn('realm_for_probe="${KEYCLOAK_REALM:-shopnoltd}"', self.source)
        self.assertIn('"http://127.0.0.1:18080/realms/${realm_for_probe}/.well-known/openid-configuration"', self.source)

    @staticmethod
    def make_token(claims):
        payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
        return "header." + payload + ".signature"

    def valid_claims(self):
        return {
            "iss": "https://auth.shopnoltd.dpdns.org/realms/shopnoltd",
            "azp": "shopnoltd-keycloak-readiness-audit",
            "exp": 2000000000,
            "resource_access": {
                "realm-management": {"roles": ["view-users", "query-users", "view-realm"]}
            },
            "realm_access": {"roles": ["default-roles-shopnoltd"]},
        }

    def test_valid_token_claims_return_exact_read_roles(self):
        roles = verify_audit_token_claims(
            self.make_token(self.valid_claims()),
            "shopnoltd-keycloak-readiness-audit",
            "shopnoltd",
            "https://auth.shopnoltd.dpdns.org/realms/shopnoltd",
            now=1900000000,
        )
        self.assertEqual(roles, ["query-users", "view-realm", "view-users"])

    def test_wrong_issuer_fails_closed(self):
        claims = self.valid_claims()
        claims["iss"] = "http://attacker.invalid/realms/shopnoltd"
        with self.assertRaisesRegex(RuntimeError, "issuer"):
            verify_audit_token_claims(self.make_token(claims), "shopnoltd-keycloak-readiness-audit", "shopnoltd", "https://auth.shopnoltd.dpdns.org/realms/shopnoltd", now=1900000000)

    def test_wrong_client_fails_closed(self):
        claims = self.valid_claims()
        claims["azp"] = "shopnoltd-web"
        with self.assertRaisesRegex(RuntimeError, "dedicated audit client"):
            verify_audit_token_claims(self.make_token(claims), "shopnoltd-keycloak-readiness-audit", "shopnoltd", "https://auth.shopnoltd.dpdns.org/realms/shopnoltd", now=1900000000)

    def test_expired_token_fails_closed(self):
        claims = self.valid_claims()
        claims["exp"] = 100
        with self.assertRaisesRegex(RuntimeError, "expired"):
            verify_audit_token_claims(self.make_token(claims), "shopnoltd-keycloak-readiness-audit", "shopnoltd", "https://auth.shopnoltd.dpdns.org/realms/shopnoltd", now=1900000000)

    def test_extra_realm_management_role_fails_closed(self):
        claims = self.valid_claims()
        claims["resource_access"]["realm-management"]["roles"].append("manage-users")
        with self.assertRaisesRegex(RuntimeError, "exactly match"):
            verify_audit_token_claims(self.make_token(claims), "shopnoltd-keycloak-readiness-audit", "shopnoltd", "https://auth.shopnoltd.dpdns.org/realms/shopnoltd", now=1900000000)

    def test_builtin_admin_role_in_other_claim_fails_closed(self):
        claims = self.valid_claims()
        claims["realm_access"]["roles"].append("realm-admin")
        with self.assertRaisesRegex(RuntimeError, "administrative role"):
            verify_audit_token_claims(self.make_token(claims), "shopnoltd-keycloak-readiness-audit", "shopnoltd", "https://auth.shopnoltd.dpdns.org/realms/shopnoltd", now=1900000000)


if __name__ == "__main__":
    unittest.main()
