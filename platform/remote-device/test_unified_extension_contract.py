#!/usr/bin/env python3
"""Static contract tests for the single Shopnoltd browser extension package."""
import base64
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "browser-extension"
MANIFEST = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
BACKGROUND = (EXT / "background.js").read_text(encoding="utf-8")
POPUP = (EXT / "popup.js").read_text(encoding="utf-8")
HTML = (EXT / "popup.html").read_text(encoding="utf-8")
README = (EXT / "README.md").read_text(encoding="utf-8")
WORKSPACE = (ROOT / "platform/web-portal/src/pages/AgentWorkspace.jsx").read_text(encoding="utf-8")
AGENT_DEPLOYMENT = (ROOT / "k8s/services/agent-service/deployment.yaml").read_text(encoding="utf-8")


class UnifiedExtensionContractTests(unittest.TestCase):
    def test_one_manifest_contains_agent_and_presence_capabilities(self):
        self.assertEqual(MANIFEST["manifest_version"], 3)
        self.assertEqual(MANIFEST["name"], "Shopnoltd Universal Agent")
        self.assertIn("tabs", MANIFEST["permissions"])
        self.assertIn("scripting", MANIFEST["permissions"])
        self.assertIn("alarms", MANIFEST["permissions"])
        self.assertIn("https://devices.shopnoltd.dpdns.org/*", MANIFEST["host_permissions"])
        self.assertIn("https://agent.shopnoltd.dpdns.org/*", MANIFEST["host_permissions"])
        self.assertIn("https://shopnoltd.dpdns.org/*", MANIFEST["externally_connectable"]["matches"])

    def test_extension_grant_requires_explicit_workspace_user_action(self):
        self.assertIn("onClick={connectAgentBrowser}", WORKSPACE)
        self.assertNotIn("extensionAutoConnectRef", WORKSPACE)

    def test_manifest_key_matches_workspace_external_extension_id(self):
        public_key = base64.b64decode(MANIFEST["key"], validate=True)
        digest = hashlib.sha256(public_key).digest()[:16]
        extension_id = "".join(
            chr(ord("a") + nibble)
            for byte in digest
            for nibble in (byte >> 4, byte & 0x0F)
        )
        self.assertEqual(extension_id, "ljgfebpfnjjogghaglblhdkihblpcgja")
        self.assertIn(
            "const SHOPNO_AGENT_EXTENSION_ID = '" + extension_id + "'",
            WORKSPACE,
        )
        self.assertIn("value: " + extension_id, AGENT_DEPLOYMENT)

    def test_websocket_auth_uses_connection_scoped_one_time_grant(self):
        connect_section = BACKGROUND[BACKGROUND.index("function connect(grant)"):BACKGROUND.index("// ---------- helpers ----------")]
        self.assertIn('socket.send(JSON.stringify({ type: "auth", grant }))', connect_section)
        self.assertNotIn('grant: authGrant', connect_section)

    def test_presence_pairing_uses_one_time_code_and_narrow_endpoints(self):
        self.assertIn("/api/browser-session/consume", BACKGROUND)
        self.assertIn("/api/browser-session/heartbeat", BACKGROUND)
        self.assertIn("pairing_secret: pairingSecret", BACKGROUND)
        self.assertIn("PRESENCE_ALARM", BACKGROUND)
        self.assertIn("periodInMinutes: 1", BACKGROUND)
        self.assertIn("presenceToken", BACKGROUND)
        self.assertIn("presenceHeartbeatInFlight", BACKGROUND)
        self.assertIn("presenceLastHeartbeatAt", BACKGROUND)
        self.assertIn("presenceHeartbeatToken", BACKGROUND)
        self.assertIn("presenceHeartbeatToken === presence.presenceToken", BACKGROUND)
        self.assertIn("180000", BACKGROUND)
        self.assertIn('? "connected" : "pending"', BACKGROUND)
        self.assertIn("heartbeat is not recently confirmed", POPUP)
        pairing_section = BACKGROUND[BACKGROUND.index('} else if (m.type === "pair_presence")'):BACKGROUND.index('} else if (m.type === "disconnect_presence")')]
        self.assertIn("presenceLastHeartbeatAt: null", pairing_section)
        self.assertIn("presenceLastHeartbeatAt: Date.now()", BACKGROUND[BACKGROUND.index("async function presenceHeartbeat"):BACKGROUND.index("async function ensurePresenceAlarm")])
        self.assertIn("return { ok: true, heartbeatOk }", BACKGROUND)
        self.assertIn("first heartbeat is pending", POPUP)

    def test_grants_are_connection_scoped_and_not_retained_globally(self):
        agent_socket_section = BACKGROUND[BACKGROUND.index("function connect(grant)"):BACKGROUND.index("// ---------- helpers ----------")]
        self.assertIn('socket.send(JSON.stringify({ type: "auth", grant }))', agent_socket_section)
        self.assertNotIn("authGrant", BACKGROUND)
        self.assertNotIn("presenceToken", agent_socket_section)
        self.assertNotIn("sessionToken", agent_socket_section)

    def test_attach_binds_the_popup_verified_tab_id_and_rechecks_permission(self):
        attach_section = BACKGROUND[BACKGROUND.index('} else if (m.type === "attach")'):BACKGROUND.index('} else if (m.type === "log")')]
        self.assertIn("chrome.tabs.get(m.tabId)", attach_section)
        self.assertIn("siteAllowed(tab.url)", attach_section)
        self.assertIn("isHttp(tab.url)", attach_section)
        self.assertNotIn("chrome.tabs.query({ active: true, currentWindow: true })", attach_section)
        self.assertIn('send({ type: "attach", tabId: tab.id })', POPUP)

    def test_click_observes_navigation_before_dispatch_and_returns_fresh_metadata(self):
        watcher = BACKGROUND[BACKGROUND.index("function watchTabNavigation"):BACKGROUND.index("async function inPage")]
        self.assertIn("chrome.tabs.onUpdated.addListener(onUpdated)", watcher)
        self.assertIn('changeInfo.status === "loading"', watcher)
        self.assertIn('changeInfo.status === "complete"', watcher)
        click_section = BACKGROUND[BACKGROUND.index('case "click":'):BACKGROUND.index('case "select":')]
        self.assertIn("const navigation = watchTabNavigation(tabId)", click_section)
        self.assertIn("await navigation.promise", click_section)
        self.assertIn("navigation started but did not complete", watcher)
        self.assertIn("rejectPromise(new Error(message))", watcher)
        self.assertIn("const currentTab = await chrome.tabs.get(tabId)", click_section)
        self.assertIn("url: currentTab.url", click_section)
        self.assertIn("title: currentTab.title", click_section)

    def test_agent_tab_registry_serializes_concurrent_mutations(self):
        registry = BACKGROUND[BACKGROUND.index("// ---------- agent tab registry"):BACKGROUND.index("// ---------- log ----------")]
        self.assertIn("let agentTabsMutation = Promise.resolve()", registry)
        self.assertIn("function mutateAgentTabs(mutator)", registry)
        self.assertIn("agentTabsMutation.then(async () =>", registry)
        self.assertIn("return readAgentTabs()", registry)
        self.assertIn("mutateAgentTabs((tabs) =>", registry)
        self.assertIn("mutateAgentTabs((tabs, last) =>", registry)

    def test_popup_has_both_workflows_in_one_extension(self):
        for element_id in ("workspace", "grant", "attach", "pair", "unpair", "device", "code"):
            self.assertIn('id="' + element_id + '"', HTML)
        self.assertIn("pair_presence", POPUP)
        self.assertIn("disconnect_presence", POPUP)
        self.assertIn("Connect Chrome / Edge", POPUP)

    def test_docs_do_not_overclaim_mobile_or_non_chromium_support(self):
        self.assertIn("Firefox, Safari, Android browsers", README)
        self.assertIn("not yet verified", README.lower())
        self.assertIn("presence only", README.lower())

    def test_permission_request_is_invoked_from_the_popup_user_gesture(self):
        grant_section = POPUP[POPUP.index('grantButton.onclick ='):POPUP.index('document.getElementById("attach").onclick')]
        self.assertIn("chrome.permissions.request({ origins: [origin + \"/*\"] })", grant_section)
        self.assertNotIn("await chrome.tabs.query", grant_section)
        self.assertIn("popupActiveTab", grant_section)

    def test_open_reports_load_timeout_instead_of_returning_stale_tab_as_success(self):
        wait_load = BACKGROUND[BACKGROUND.index("async function waitLoad"):BACKGROUND.index("// Watch navigation")]
        self.assertIn("throw new Error(\"page load timed out", wait_load)
        open_start = BACKGROUND.index('if (cmd.action === "open")')
        open_end = BACKGROUND.index('const { last } = await chrome.storage.session.get("last")', open_start)
        open_section = BACKGROUND[open_start:open_end]
        self.assertIn("await waitLoad(t.id)", open_section)


if __name__ == "__main__":
    unittest.main()
