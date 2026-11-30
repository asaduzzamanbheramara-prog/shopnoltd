import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

import app as gateway


class WorkspaceRequest:
    def __init__(self, payload=None):
        self.payload = payload or {}

    async def json(self):
        return self.payload


class DeviceWorkspaceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.windows = {
            "id": "windows-device-123456",
            "name": "Windows PC",
            "platform": "windows",
            "owner_id": "owner-1",
            "shared_user_ids": [],
            "executor_enabled": True,
            "status": "online",
            "meshcentral_node_id": "mesh-node-1",
            "agent_version": "2.1",
            "hostname": "WIN-PC",
        }

    async def test_owner_gets_desktop_capabilities_and_named_operations(self):
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "owner-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=AsyncMock(return_value=[self.windows])):
            result = await gateway.device_workspace(self.windows["id"], None)
        self.assertTrue(result["capabilities"]["screen_view"])
        self.assertTrue(result["capabilities"]["remote_input"])
        self.assertTrue(result["capabilities"]["diagnostics"])
        self.assertIn("k8s.pods", result["available_operations"])
        self.assertFalse(result["capabilities"]["interactive_terminal"])
        self.assertFalse(result["capabilities"]["file_manager"])

    async def test_chrome_browser_profile_requires_owner_consented_extension_session(self):
        chrome = dict(self.windows, id="chrome-device-123456", platform="chrome", meshcentral_node_id=None, executor_enabled=False, status="pending")
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={"subject": "owner-1", "is_platform_admin": False})), patch.object(gateway, "registry_control_request", new=AsyncMock(return_value=[chrome])):
            result = await gateway.device_workspace(chrome["id"], None)
        self.assertFalse(result["capabilities"]["diagnostics"])
        self.assertIn("Manifest V3 extension", result["capabilities"]["reason"])

    async def test_android_only_exposes_limited_diagnostics(self):
        android = dict(self.windows, id="android-device-123456", platform="android", meshcentral_node_id=None)
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "owner-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=AsyncMock(return_value=[android])):
            result = await gateway.device_workspace(android["id"], None)
        self.assertFalse(result["capabilities"]["screen_view"])
        self.assertIn("system.info", result["available_operations"])
        self.assertIn("android.battery", result["available_operations"])
        self.assertIn("android.network", result["available_operations"])
        self.assertFalse(result["capabilities"]["remote_input"])
        self.assertNotIn("wsl.info", result["available_operations"])
        self.assertNotIn("disk.status", result["available_operations"])
        self.assertNotIn("memory.status", result["available_operations"])

    async def test_platform_admin_can_read_any_registered_device_workspace(self):
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "admin-1", "is_platform_admin": True,
        })), patch.object(gateway, "registry_control_request", new=AsyncMock(return_value=[self.windows])):
            result = await gateway.device_workspace(self.windows["id"], None)
        self.assertEqual(result["device_id"], self.windows["id"])
        self.assertTrue(result["capabilities"]["diagnostics"])

    async def test_explicitly_shared_user_can_read_workspace(self):
        shared = dict(self.windows, shared_user_ids=["shared-user-1"])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "shared-user-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=AsyncMock(return_value=[shared])):
            result = await gateway.device_workspace(shared["id"], None)
        self.assertEqual(result["device_id"], shared["id"])

    async def test_shared_user_can_submit_allowlisted_control_job(self):
        shared = dict(self.windows, shared_user_ids=["shared-user-1"])
        registry = AsyncMock(side_effect=[
            [shared],
            {"ok": True, "job_id": "shared-job-1", "device_id": self.windows["id"], "status": "queued"},
        ])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "shared-user-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.create_device_workspace_job(
                self.windows["id"], WorkspaceRequest({"operation": "system.info"})
            )
        self.assertEqual(result["job_id"], "shared-job-1")
        self.assertIn(b'"created_by":"shared-user-1"', registry.await_args_list[1].args[2])

    async def test_unrelated_user_cannot_read_workspace(self):
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "intruder", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=AsyncMock(return_value=[self.windows])):
            with self.assertRaises(HTTPException) as raised:
                await gateway.device_workspace(self.windows["id"], None)
        self.assertEqual(raised.exception.status_code, 404)

    async def test_owner_can_submit_only_allowlisted_job(self):
        registry = AsyncMock(return_value=[self.windows])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "owner-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            with self.assertRaises(HTTPException) as raised:
                await gateway.create_device_workspace_job(
                    self.windows["id"], WorkspaceRequest({"operation": "shell.exec", "command": "whoami"})
                )
            self.assertEqual(raised.exception.status_code, 400)
            registry.assert_awaited_once_with("GET", "/api/devices", parse_json=True)

    async def test_platform_admin_can_submit_job_for_another_users_device(self):
        registry = AsyncMock(side_effect=[
            [self.windows],
            {"ok": True, "job_id": "admin-job-1", "device_id": self.windows["id"], "status": "queued"},
        ])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "platform-admin", "is_platform_admin": True,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.create_device_workspace_job(
                self.windows["id"], WorkspaceRequest({"operation": "system.info"})
            )
        self.assertEqual(result["job_id"], "admin-job-1")
        self.assertIn(b'"created_by":"platform-admin"', registry.await_args_list[1].args[2])

    async def test_owner_job_is_bound_to_device(self):
        registry = AsyncMock(side_effect=[
            [self.windows],
            {"ok": True, "job_id": "job-1", "device_id": self.windows["id"], "status": "queued"},
        ])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "owner-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.create_device_workspace_job(
                self.windows["id"], WorkspaceRequest({"operation": "system.info"})
            )
        self.assertEqual(result["job_id"], "job-1")
        call = registry.await_args_list[1]
        self.assertEqual(call.args[:2], ("POST", "/api/control/jobs"))
        self.assertIn(b'"device_id":"windows-device-123456"', call.args[2])

    async def test_job_result_cannot_be_read_through_another_device(self):
        other = dict(self.windows, id="other-device-123456")
        registry = AsyncMock(side_effect=[
            [self.windows],
            {"job_id": "job-1", "device_id": other["id"], "status": "completed"},
        ])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "owner-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            with self.assertRaises(HTTPException) as raised:
                await gateway.get_device_workspace_job(self.windows["id"], "job-1", None)
        self.assertEqual(raised.exception.status_code, 404)

    async def test_admin_can_provision_device_for_selected_user(self):
        registry = AsyncMock(return_value={"id": "new-device", "owner_id": "target-user", "enrollment_token": "must-not-leak"})
        request = WorkspaceRequest({"name": "User laptop", "platform": "windows", "owner_id": "target-user"})
        request.body = AsyncMock(return_value=b'{"name":"User laptop","platform":"windows","owner_id":"target-user"}')
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "admin-1", "is_platform_admin": True,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.create_device(request)
        self.assertEqual(result["owner_id"], "target-user")
        self.assertNotIn("enrollment_token", result)
        payload = __import__("json").loads(registry.await_args.args[2])
        self.assertEqual(payload["owner_id"], "target-user")

    async def test_regular_user_cannot_assign_device_to_another_user(self):
        registry = AsyncMock(return_value={"id": "new-device", "owner_id": "owner-1"})
        request = WorkspaceRequest({"name": "Laptop", "platform": "windows", "owner_id": "victim"})
        request.body = AsyncMock(return_value=b'{"name":"Laptop","platform":"windows","owner_id":"victim"}')
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "owner-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.create_device(request)
        payload = __import__("json").loads(registry.await_args.args[2])
        self.assertEqual(payload["owner_id"], "owner-1")


    async def test_chrome_owner_can_create_short_lived_remote_browser_session(self):
        chrome = dict(self.windows, platform="chrome", meshcentral_node_id=None)
        broker = SimpleNamespace(set=AsyncMock(), sadd=AsyncMock(), expire=AsyncMock(), xadd=AsyncMock())
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "verify_user", new=AsyncMock(return_value={"subject": "owner-1", "is_platform_admin": False})), \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)):
            result = await gateway.create_browser_session(chrome["id"], None)
        self.assertTrue(result["consent_required"])
        self.assertEqual(result["expires_in"], gateway.BROWSER_SESSION_TTL_SECONDS)
        key, raw = broker.set.await_args.args[:2]
        record = __import__("json").loads(raw)
        self.assertEqual(key, "shopnoltd:browser-session:" + result["session_id"])
        self.assertEqual(record["device_id"], chrome["id"])
        self.assertEqual(record["created_by"], "owner-1")
        self.assertEqual(record["agent_token_hash"], __import__("hashlib").sha256(result["agent_token"].encode()).hexdigest())

    async def test_brave_owner_can_create_remote_browser_session(self):
        brave = dict(self.windows, platform="brave")
        broker = SimpleNamespace(set=AsyncMock(), sadd=AsyncMock(), expire=AsyncMock(), xadd=AsyncMock())
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=brave)), \
             patch.object(gateway, "verify_user", new=AsyncMock(return_value={"subject": "owner-1", "is_platform_admin": False})), \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)):
            result = await gateway.create_browser_session(brave["id"], None)
        self.assertTrue(result["consent_required"])
        self.assertEqual(broker.sadd.await_args.args[0], f"shopnoltd:browser-sessions:{brave['id']}")

    async def test_admin_cannot_pair_the_admins_local_browser_as_another_users_device(self):
        chrome = dict(self.windows, platform="chrome")
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "verify_user", new=AsyncMock(return_value={"subject": "admin-1", "is_platform_admin": True})):
            with self.assertRaises(HTTPException) as raised:
                await gateway.create_browser_session(chrome["id"], None)
        self.assertEqual(raised.exception.status_code, 403)

    async def test_non_chromium_browser_cannot_start_extension_session(self):
        firefox = dict(self.windows, platform="firefox")
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=firefox)):
            with self.assertRaises(HTTPException) as raised:
                await gateway.create_browser_session(firefox["id"], None)
        self.assertEqual(raised.exception.status_code, 409)

    async def test_shared_user_can_mint_one_minute_viewer_ticket(self):
        chrome = dict(self.windows, platform="edge")
        broker = SimpleNamespace(set=AsyncMock())
        record = {"session_id": "session-123", "device_id": chrome["id"], "revoked": False}
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "verify_user", new=AsyncMock(return_value={"subject": "shared-user-1", "is_platform_admin": False})), \
             patch.object(gateway, "load_browser_session", new=AsyncMock(return_value=record)), \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)):
            result = await gateway.create_browser_viewer_ticket(chrome["id"], "session-123", None)
        self.assertEqual(result["expires_in"], gateway.BROWSER_VIEWER_TICKET_TTL_SECONDS)
        self.assertTrue(result["ticket"])
        stored = __import__("json").loads(broker.set.await_args.args[1])
        self.assertEqual(stored, {"session_id": "session-123", "subject": "shared-user-1"})


    async def test_revoked_browser_session_remains_listed_for_audit(self):
        chrome = dict(self.windows, platform="chrome")
        broker = SimpleNamespace(smembers=AsyncMock(return_value={"session-1"}), srem=AsyncMock())
        record = {"session_id": "session-1", "device_id": chrome["id"], "revoked": True, "agent_connected": False}
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)), \
             patch.object(gateway, "load_browser_session", new=AsyncMock(return_value=record)):
            result = await gateway.list_browser_sessions(chrome["id"], None)
        self.assertTrue(result[0]["revoked"])

    async def test_owner_can_read_metadata_audit_after_session_revoke(self):
        chrome = dict(self.windows, platform="chrome")
        broker = SimpleNamespace(xrevrange=AsyncMock(return_value=[("1-0", {"type": "session.revoked", "actor": "owner-1"})]))
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "load_browser_session", new=AsyncMock(return_value={"device_id": chrome["id"], "revoked": True})) as load, \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)):
            events = await gateway.list_browser_session_audit(chrome["id"], "session-1", None)
        load.assert_awaited_once_with("session-1", allow_revoked=True)
        self.assertEqual(events[0]["type"], "session.revoked")

    async def test_shared_user_can_list_browser_sessions_without_agent_secrets(self):
        chrome = dict(self.windows, platform="chrome")
        broker = SimpleNamespace(
            smembers=AsyncMock(return_value={"session-1"}),
            srem=AsyncMock(),
        )
        record = {
            "session_id": "session-1", "device_id": chrome["id"],
            "created_by": "owner-1", "created_at": 123, "agent_connected": True,
            "agent_token_hash": "must-not-leak",
        }
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)), \
             patch.object(gateway, "load_browser_session", new=AsyncMock(return_value=record)):
            result = await gateway.list_browser_sessions(chrome["id"], None)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["agent_connected"])
        self.assertNotIn("agent_token_hash", result[0])


    async def test_platform_admin_can_submit_allowlisted_job_to_any_users_device(self):
        user_device = dict(self.windows, owner_id="ordinary-user-42")
        registry = AsyncMock(side_effect=[
            [user_device],
            {"ok": True, "job_id": "admin-job-1", "device_id": user_device["id"], "status": "queued"},
        ])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "admin-1", "is_platform_admin": True,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.create_device_workspace_job(
                user_device["id"], WorkspaceRequest({"operation": "system.info"})
            )
        self.assertEqual(result["job_id"], "admin-job-1")
        self.assertIn(b'"created_by":"admin-1"', registry.await_args_list[1].args[2])

    async def test_unrelated_non_admin_cannot_submit_job_to_users_device(self):
        user_device = dict(self.windows, owner_id="ordinary-user-42", shared_user_ids=[])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "unrelated-user", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=AsyncMock(return_value=[user_device])):
            with self.assertRaises(HTTPException) as raised:
                await gateway.create_device_workspace_job(
                    user_device["id"], WorkspaceRequest({"operation": "system.info"})
                )
        self.assertEqual(raised.exception.status_code, 404)


    async def test_platform_admin_can_create_share_for_any_users_device(self):
        user_device = dict(self.windows, owner_id="ordinary-user-42")
        registry = AsyncMock(side_effect=[
            [user_device],
            {"token": "one-time-share-token", "expires_at": "2030-01-01T00:00:00Z"},
        ])
        request = WorkspaceRequest({"expires_in_hours": 12})
        request.body = AsyncMock(return_value=b'{"expires_in_hours":12}')
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "admin-1", "is_platform_admin": True,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.create_device_share(user_device["id"], request)
        self.assertEqual(result["device_id"], user_device["id"])
        self.assertTrue(result["single_use"])
        self.assertIn("/?share=one-time-share-token", result["share_url"])
        payload = __import__("json").loads(registry.await_args_list[1].args[2])
        self.assertEqual(payload["created_by"], "admin-1")
        self.assertEqual(payload["expires_in_hours"], 12)

    async def test_unrelated_user_cannot_create_share_for_users_device(self):
        user_device = dict(self.windows, owner_id="ordinary-user-42")
        registry = AsyncMock(return_value=[user_device])
        request = WorkspaceRequest({"expires_in_hours": 12})
        request.body = AsyncMock(return_value=b'{"expires_in_hours":12}')
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "unrelated-user", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            with self.assertRaises(HTTPException) as raised:
                await gateway.create_device_share(user_device["id"], request)
        self.assertEqual(raised.exception.status_code, 404)
        registry.assert_awaited_once_with("GET", "/api/devices", parse_json=True)

    async def test_platform_admin_can_revoke_share_from_any_users_device(self):
        user_device = dict(self.windows, owner_id="ordinary-user-42")
        registry = AsyncMock(side_effect=[
            [user_device],
            {"ok": True, "revoked": True},
        ])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "admin-1", "is_platform_admin": True,
        })), patch.object(gateway, "registry_control_request", new=registry):
            result = await gateway.revoke_device_share(user_device["id"], "shared-user-1", None)
        self.assertEqual(result, {"ok": True, "revoked": True})
        registry.assert_awaited_with("DELETE", f"/api/devices/{user_device['id']}/shares/shared-user-1")

    async def test_unrelated_user_cannot_revoke_share_from_users_device(self):
        user_device = dict(self.windows, owner_id="ordinary-user-42")
        registry = AsyncMock(return_value=[user_device])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "unrelated-user", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            with self.assertRaises(HTTPException) as raised:
                await gateway.revoke_device_share(user_device["id"], "shared-user-1", None)
        self.assertEqual(raised.exception.status_code, 404)
        registry.assert_awaited_once_with("GET", "/api/devices", parse_json=True)


    async def test_linux_cannot_submit_windows_only_diagnostics(self):
        linux = dict(self.windows, platform="linux", meshcentral_node_id=None)
        registry = AsyncMock(return_value=[linux])
        with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
            "subject": "owner-1", "is_platform_admin": False,
        })), patch.object(gateway, "registry_control_request", new=registry):
            with self.assertRaises(HTTPException) as raised:
                await gateway.create_device_workspace_job(
                    linux["id"], WorkspaceRequest({"operation": "windows.info"})
                )
        self.assertEqual(raised.exception.status_code, 400)
        self.assertIn("not supported by this device platform", raised.exception.detail)
        registry.assert_awaited_once_with("GET", "/api/devices", parse_json=True)

    async def test_android_cannot_submit_windows_or_kubernetes_diagnostics(self):
        android = dict(self.windows, platform="android", meshcentral_node_id=None)
        for operation in ("windows.info", "k8s.pods", "wsl.info"):
            registry = AsyncMock(return_value=[android])
            with patch.object(gateway, "verify_user", new=AsyncMock(return_value={
                "subject": "owner-1", "is_platform_admin": False,
            })), patch.object(gateway, "registry_control_request", new=registry):
                with self.assertRaises(HTTPException) as raised:
                    await gateway.create_device_workspace_job(
                        android["id"], WorkspaceRequest({"operation": operation})
                    )
            self.assertEqual(raised.exception.status_code, 400)
            registry.assert_awaited_once_with("GET", "/api/devices", parse_json=True)


    async def test_platform_admin_can_view_owner_consented_browser_session(self):
        chrome = dict(self.windows, platform="chrome", owner_id="ordinary-user-42")
        broker = SimpleNamespace(set=AsyncMock())
        record = {
            "session_id": "owner-session-1",
            "device_id": chrome["id"],
            "owner_id": "ordinary-user-42",
            "revoked": False,
        }
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "verify_user", new=AsyncMock(return_value={
                 "subject": "platform-admin", "is_platform_admin": True,
             })), \
             patch.object(gateway, "load_browser_session", new=AsyncMock(return_value=record)), \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)):
            result = await gateway.create_browser_viewer_ticket(
                chrome["id"], "owner-session-1", None
            )
        self.assertTrue(result["ticket"])
        stored = __import__("json").loads(broker.set.await_args.args[1])
        self.assertEqual(stored, {
            "session_id": "owner-session-1",
            "subject": "platform-admin",
        })

    async def test_platform_admin_can_revoke_owner_consented_browser_session(self):
        chrome = dict(self.windows, platform="edge", owner_id="ordinary-user-42")
        record = {
            "session_id": "owner-session-2",
            "device_id": chrome["id"],
            "owner_id": "ordinary-user-42",
            "revoked": False,
            "agent_token_hash": "sensitive-hash",
        }
        broker = SimpleNamespace(
            set=AsyncMock(), expire=AsyncMock(), xadd=AsyncMock(), publish=AsyncMock(),
        )
        with patch.object(gateway, "owned_device", new=AsyncMock(return_value=chrome)), \
             patch.object(gateway, "verify_user", new=AsyncMock(return_value={
                 "subject": "platform-admin", "is_platform_admin": True,
             })), \
             patch.object(gateway, "load_browser_session", new=AsyncMock(return_value=record)), \
             patch.object(gateway, "browser_broker", new=AsyncMock(return_value=broker)):
            result = await gateway.revoke_browser_session(
                chrome["id"], "owner-session-2", None
            )
        self.assertTrue(result["revoked"])
        saved = __import__("json").loads(broker.set.await_args.args[1])
        self.assertTrue(saved["revoked"])
        self.assertNotIn("agent_token_hash", saved)
        self.assertEqual(broker.publish.await_count, 2)


if __name__ == "__main__":
    unittest.main()
