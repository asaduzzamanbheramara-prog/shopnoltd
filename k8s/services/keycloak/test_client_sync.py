import importlib.util
import urllib.error
import urllib.parse
from pathlib import Path
import json
from unittest import TestCase, main
from unittest.mock import patch

MODULE_PATH = Path(__file__).with_name("client-sync.py")
SPEC = importlib.util.spec_from_file_location("client_sync", MODULE_PATH)
client_sync = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(client_sync)


class KeycloakReadinessTests(TestCase):
    def test_readiness_wait_returns_when_management_endpoint_is_healthy(self):
        class HealthyResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        with patch.object(client_sync.urllib.request, "urlopen", return_value=HealthyResponse()) as open_url:
            with patch.object(client_sync.time, "sleep") as sleep:
                client_sync.wait_for_keycloak_ready(retry_attempts=3, poll_seconds=0)

        open_url.assert_called_once_with(client_sync.KEYCLOAK_HEALTH_URL, timeout=5)
        sleep.assert_not_called()

    def test_readiness_wait_retries_connection_refused_then_succeeds(self):
        class HealthyResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        failures = [
            urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")),
            HealthyResponse(),
        ]
        with patch.object(client_sync.urllib.request, "urlopen", side_effect=failures) as open_url:
            with patch.object(client_sync.time, "sleep") as sleep:
                client_sync.wait_for_keycloak_ready(retry_attempts=3, poll_seconds=0)

        self.assertEqual(open_url.call_count, 2)
        sleep.assert_called_once_with(0)

    def test_readiness_wait_fails_clearly_after_bounded_retries(self):
        failure = urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        with patch.object(client_sync.urllib.request, "urlopen", side_effect=failure) as open_url:
            with patch.object(client_sync.time, "sleep"):
                with self.assertRaisesRegex(RuntimeError, "did not become ready.*after 2 checks"):
                    client_sync.wait_for_keycloak_ready(retry_attempts=2, poll_seconds=0)

        self.assertEqual(open_url.call_count, 2)


class LoginBrokerFlowTests(TestCase):
    def test_social_providers_get_separate_login_and_signup_aliases(self):
        environment = {
            "GOOGLE_CLIENT_ID": "google-id",
            "GOOGLE_CLIENT_SECRET": "google-secret",
            "FACEBOOK_LOGIN_APP_ID": "facebook-id",
            "FACEBOOK_LOGIN_APP_SECRET": "facebook-secret",
            "GITHUB_CLIENT_ID": "github-id",
            "GITHUB_CLIENT_SECRET": "github-secret",
        }
        with patch.dict("os.environ", environment, clear=False):
            with patch.object(client_sync, "ensure_login_first_broker_flow") as ensure_flow:
                with patch.object(client_sync, "sync_social_provider", return_value=True) as sync_provider:
                    client_sync.sync_social_providers("test-token")

        ensure_flow.assert_called_once_with("test-token")
        self.assertEqual(
            [(call.args[1], call.args[3] if len(call.args) > 3 else "first broker login") for call in sync_provider.call_args_list],
            [
                ("google", client_sync.LOGIN_FIRST_BROKER_FLOW),
                ("google-signup", "first broker login"),
                ("facebook", client_sync.LOGIN_FIRST_BROKER_FLOW),
                ("facebook-signup", "first broker login"),
                ("github", client_sync.LOGIN_FIRST_BROKER_FLOW),
                ("github-signup", "first broker login"),
            ],
        )

    def test_primary_social_login_is_visible_and_signup_alias_is_hidden(self):
        provider = client_sync.SOCIAL_PROVIDERS["facebook"]
        environment = {
            provider["clientIdEnv"]: "facebook-id",
            provider["clientSecretEnv"]: "facebook-secret",
        }

        for alias, hide_on_login in (("facebook", False), ("facebook-signup", True)):
            requests = []

            def fake_request(method, path, token=None, body=None, form=False):
                requests.append((method, path, body))
                if method == "GET":
                    return 404, None
                if method == "POST":
                    return 201, None
                self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

            with patch.dict("os.environ", environment, clear=False):
                with patch.object(client_sync, "request", side_effect=fake_request):
                    self.assertTrue(
                        client_sync.sync_social_provider(
                            "test-token", alias, provider, hide_on_login=hide_on_login
                        )
                    )

            created = next(body for method, path, body in requests if method == "POST")
            self.assertEqual(created["hideOnLogin"], hide_on_login, alias)


    def test_oauth_social_providers_do_not_trust_unverified_email_claims(self):
        for alias in ("facebook", "github"):
            provider = client_sync.SOCIAL_PROVIDERS[alias]
            environment = {
                provider["clientIdEnv"]: alias + "-id",
                provider["clientSecretEnv"]: alias + "-secret",
            }
            requests = []

            def fake_request(method, path, token=None, body=None, form=False):
                requests.append((method, path, body))
                if method == "GET":
                    return 404, None
                if method == "POST":
                    return 201, None
                self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

            with patch.dict("os.environ", environment, clear=False):
                with patch.object(client_sync, "request", side_effect=fake_request):
                    self.assertTrue(
                        client_sync.sync_social_provider("test-token", alias, provider)
                    )

            created = next(body for method, path, body in requests if method == "POST")
            self.assertFalse(created["trustEmail"], alias)
            self.assertEqual(created["firstBrokerLoginFlowAlias"], "first broker login")


    def test_login_flow_updates_each_execution_using_keycloak_api_contract(self):
        top = {"id": "login-flow-id", "alias": client_sync.LOGIN_FIRST_BROKER_FLOW}
        executions = [
            {"id": "create-user", "providerId": "idp-create-user-if-unique", "requirement": "ALTERNATIVE", "level": 1},
            {"id": "confirm-link", "providerId": "idp-confirm-link", "requirement": "REQUIRED", "level": 2},
            {"id": "verify-email", "providerId": "idp-email-verification", "requirement": "ALTERNATIVE", "level": 3},
            {"id": "reauth", "providerId": "idp-username-password-form", "requirement": "REQUIRED", "level": 4},
        ]
        calls = []
        flow_reads = 0

        def fake_request(method, path, token=None, body=None, form=False):
            nonlocal flow_reads
            calls.append((method, path, body))
            if method == "GET" and path.endswith("/authentication/flows"):
                flow_reads += 1
                if flow_reads == 1:
                    return 200, [{"id": "default-flow", "alias": "first broker login"}]
                return 200, [top]
            if method == "POST" and path.endswith("/first%20broker%20login/copy"):
                return 201, None
            if method == "GET" and path.endswith("/executions"):
                return 200, [dict(item) for item in executions]
            if method == "PUT":
                self.assertIsInstance(body, dict)
                return 204, None
            self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

        with patch.object(client_sync, "request", side_effect=fake_request):
            client_sync.ensure_login_first_broker_flow("test-token")

        updates = [body for method, path, body in calls if method == "PUT"]
        self.assertEqual(len(updates), 4)
        self.assertEqual(
            {item["id"]: item["requirement"] for item in updates},
            {
                "create-user": "DISABLED",
                "confirm-link": "DISABLED",
                "verify-email": "REQUIRED",
                "reauth": "DISABLED",
            },
        )
        self.assertTrue(any(method == "POST" and path.endswith("/first%20broker%20login/copy") for method, path, _ in calls))


    def test_login_flow_updates_nested_execution_returned_by_recursive_keycloak_api(self):
        top = {"id": "login-flow-id", "alias": client_sync.LOGIN_FIRST_BROKER_FLOW}
        # Keycloak's root executions endpoint returns nested authenticator entries
        # in the same list, with their nesting level represented by "level".
        executions = [
            {"id": "subflow", "displayName": "nested-flow", "authenticatorFlow": True, "flowId": "nested-id", "requirement": "REQUIRED", "level": 1},
            {"id": "create-user", "providerId": "idp-create-user-if-unique", "requirement": "ALTERNATIVE", "level": 2},
            {"id": "confirm-link", "providerId": "idp-confirm-link", "requirement": "REQUIRED", "level": 2},
            {"id": "email", "providerId": "idp-email-verification", "requirement": "ALTERNATIVE", "level": 2},
            {"id": "reauth", "providerId": "idp-username-password-form", "requirement": "REQUIRED", "level": 3},
        ]
        calls = []
        flow_reads = 0

        def fake_request(method, path, token=None, body=None, form=False):
            nonlocal flow_reads
            calls.append((method, path, body))
            if method == "GET" and path.endswith("/authentication/flows"):
                flow_reads += 1
                if flow_reads == 1:
                    return 200, [{"id": "default-flow", "alias": "first broker login"}]
                return 200, [top]
            if method == "POST" and path.endswith("/first%20broker%20login/copy"):
                return 201, None
            if method == "GET" and path.endswith("/executions"):
                return 200, [dict(item) for item in executions]
            if method == "PUT":
                self.assertIsInstance(body, dict)
                return 204, None
            self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

        with patch.object(client_sync, "request", side_effect=fake_request):
            client_sync.ensure_login_first_broker_flow("test-token")

        updates = [body for method, path, body in calls if method == "PUT"]
        self.assertEqual(
            {item["id"]: item["requirement"] for item in updates},
            {
                "create-user": "DISABLED",
                "confirm-link": "DISABLED",
                "email": "REQUIRED",
                "reauth": "DISABLED",
            },
        )
        execution_reads = [
            path for method, path, _ in calls
            if method == "GET" and path.endswith("/executions")
        ]
        self.assertEqual(len(execution_reads), 1)
        self.assertIn(urllib.parse.quote(client_sync.LOGIN_FIRST_BROKER_FLOW, safe=""), execution_reads[0])




class CanonicalAndWwwRedirectPolicyTests(TestCase):

    def test_apex_and_www_callbacks_are_allowlisted_for_both_browser_clients(self):
        expected = {
            "https://shopnoltd.dpdns.org/callback",
            "https://www.shopnoltd.dpdns.org/callback",
        }
        for client_id in ("shopnoltd-web", "web-portal"):
            with self.subTest(client_id=client_id):
                redirects = set(client_sync.CLIENT_CONFIG[client_id]["redirect_uris"])
                origins = set(client_sync.CLIENT_CONFIG[client_id]["web_origins"])
                self.assertTrue(expected.issubset(redirects))
                self.assertIn("https://www.shopnoltd.dpdns.org", origins)


class MailApiSwaggerClientTests(TestCase):
    def test_swagger_callback_and_origin_are_allowed_for_browser_client(self):
        self.assertIn(
            "https://mail-api.shopnoltd.dpdns.org/docs/oauth2-redirect",
            client_sync.CLIENT_CONFIG["shopnoltd-web"]["redirect_uris"],
        )
        self.assertIn(
            "https://mail-api.shopnoltd.dpdns.org",
            client_sync.CLIENT_CONFIG["shopnoltd-web"]["web_origins"],
        )

    def test_mail_service_audience_mapper_is_created_for_browser_client(self):
        calls = []

        def fake_request(method, path, token=None, body=None, form=False):
            calls.append((method, path, body))
            if method == "GET":
                return 200, []
            if method == "POST":
                return 201, None
            self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

        with patch.object(client_sync, "request", side_effect=fake_request):
            client_sync.sync_mail_audience_mapper("test-token", "client-uuid")

        created = next(body for method, _path, body in calls if method == "POST")
        self.assertEqual(created["name"], "mail-service-audience")
        self.assertEqual(created["protocolMapper"], "oidc-audience-mapper")
        self.assertEqual(created["config"]["included.custom.audience"], "mail-service")
        self.assertEqual(created["config"]["access.token.claim"], "true")
        self.assertEqual(created["config"]["id.token.claim"], "false")


    def test_shopno_agent_mcp_audience_mapper_is_scoped_to_access_tokens(self):
        calls = []

        def fake_request(method, path, token=None, body=None, form=False):
            calls.append((method, path, body))
            if method == "GET":
                return 200, []
            if method == "POST":
                return 201, None
            self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

        with patch.object(client_sync, "request", side_effect=fake_request):
            client_sync.sync_audience_mapper(
                "test-token",
                "client-uuid",
                canonical_name=client_sync.MCP_AUDIENCE_MAPPER_NAME,
                repair_name=client_sync.MCP_AUDIENCE_REPAIR_MAPPER_NAME,
                audience="shopno-agent-mcp",
            )

        created = next(body for method, _path, body in calls if method == "POST")
        self.assertEqual(created["name"], "shopno-agent-mcp-audience")
        self.assertEqual(created["protocolMapper"], "oidc-audience-mapper")
        self.assertEqual(created["config"]["included.custom.audience"], "shopno-agent-mcp")
        self.assertEqual(created["config"]["access.token.claim"], "true")
        self.assertEqual(created["config"]["id.token.claim"], "false")



class TvDeviceAuthorizationTests(TestCase):
    def test_device_authorization_is_enabled_only_for_shopnoltd_web_client(self):
        realm_path = MODULE_PATH.parents[3] / "platform" / "keycloak" / "realm-shopnoltd.json"
        realm = json.loads(realm_path.read_text(encoding="utf-8"))
        clients = {item["clientId"]: item for item in realm["clients"]}
        self.assertEqual(
            clients["shopnoltd-web"]["attributes"].get("oauth2.device.authorization.grant.enabled"),
            "true",
        )
        self.assertNotIn("oauth2DeviceAuthorizationGrantEnabled", clients["shopnoltd-web"])
        self.assertFalse(clients["shopnoltd-web"]["directAccessGrantsEnabled"])

    def test_tv_page_uses_device_code_and_never_collects_password(self):
        tv_path = MODULE_PATH.parents[3] / "platform" / "web-portal" / "public" / "tv.html"
        page = tv_path.read_text(encoding="utf-8")
        self.assertIn("auth/device", page)
        self.assertIn("urn:ietf:params:oauth:grant-type:device_code", page)
        self.assertIn("authorization_pending", page)
        self.assertIn("shopno_token", page)
        self.assertNotIn('type="password"', page.lower())
        self.assertNotIn("name=\"password\"", page.lower())


    def test_client_sync_uses_supported_attribute_for_existing_clients(self):
        for client_id, expected in (("shopnoltd-web", "true"), ("web-portal", "false")):
            with self.subTest(client_id=client_id):
                calls = []
                existing = {
                    "id": "client-uuid",
                    "redirectUris": [],
                    "webOrigins": [],
                    "attributes": {"existing.attribute": "preserved"},
                }

                def fake_request(method, path, token=None, body=None, form=False):
                    calls.append((method, path, body))
                    if method == "GET" and path.endswith("/clients/client-uuid"):
                        return 200, dict(existing)
                    if method == "GET":
                        return 200, [dict(existing)]
                    if method == "PUT":
                        existing.update(body)
                        return 204, None
                    self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

                with patch.object(client_sync, "request", side_effect=fake_request):
                    with patch.object(client_sync, "sync_api_audience_mapper"):
                        with patch.object(client_sync, "sync_ai_audience_mapper"):
                            with patch.object(client_sync, "sync_storage_audience_mapper"):
                                with patch.object(client_sync, "sync_mail_audience_mapper"):
                                    with patch.object(client_sync, "sync_optional_mcp_scopes"):
                                        client_sync.sync_client("test-token", client_id)

                updated = next(body for method, _path, body in calls if method == "PUT")
                self.assertNotIn("oauth2DeviceAuthorizationGrantEnabled", updated)
                self.assertEqual(
                    updated["attributes"]["oauth2.device.authorization.grant.enabled"],
                    expected,
                )
                self.assertEqual(updated["attributes"]["existing.attribute"], "preserved")
                self.assertFalse(updated["directAccessGrantsEnabled"])

    def test_client_sync_uses_supported_attribute_when_creating_clients(self):
        calls = []
        get_count = 0

        stored = {}

        def fake_request(method, path, token=None, body=None, form=False):
            nonlocal get_count
            calls.append((method, path, body))
            if method == "GET" and path.endswith("/clients/client-uuid"):
                return 200, dict(stored)
            if method == "GET":
                get_count += 1
                return (200, []) if get_count == 1 else (200, [dict(stored)])
            if method == "POST":
                stored.update(body)
                stored["id"] = "client-uuid"
                return 201, None
            self.fail("Unexpected Keycloak API call: {} {}".format(method, path))

        with patch.object(client_sync, "request", side_effect=fake_request):
            with patch.object(client_sync, "sync_api_audience_mapper"):
                with patch.object(client_sync, "sync_ai_audience_mapper"):
                    with patch.object(client_sync, "sync_storage_audience_mapper"):
                        with patch.object(client_sync, "sync_mail_audience_mapper"):
                            with patch.object(client_sync, "sync_optional_mcp_scopes"):
                                client_sync.sync_client("test-token", "shopnoltd-web")

        created = next(body for method, _path, body in calls if method == "POST")
        self.assertNotIn("oauth2DeviceAuthorizationGrantEnabled", created)
        self.assertEqual(
            created["attributes"]["oauth2.device.authorization.grant.enabled"],
            "true",
        )
        self.assertFalse(created["directAccessGrantsEnabled"])


    def test_client_sync_targets_public_render_keycloak_without_local_pod_dependency(self):
        job_path = MODULE_PATH.with_name("client-sync-job.yaml")
        job = job_path.read_text(encoding="utf-8")
        self.assertIn("https://auth.shopnoltd.dpdns.org", job)
        self.assertIn(
            "https://auth.shopnoltd.dpdns.org/realms/shopnoltd/.well-known/openid-configuration",
            job,
        )
        self.assertNotIn("keycloak.shopno-identity.svc.cluster.local", job)

        workflow_path = MODULE_PATH.parents[3] / ".github" / "workflows" / "keycloak-api-audience-sync.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertIn("https://auth.shopnoltd.dpdns.org", workflow)
        self.assertNotIn("keycloak.shopno-identity.svc.cluster.local", workflow)


if __name__ == "__main__":
    main()
