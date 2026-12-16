import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("LITELLM_MASTER_KEY", "ci-only-not-a-real-key")
os.environ.setdefault("WORKSPACE", tempfile.mkdtemp(prefix="shopno-agent-device-tests-"))

import main


class DeviceAgentToolPolicyTests(unittest.TestCase):
    def test_device_tools_are_registered_with_fixed_read_only_operations(self):
        tools = {item["function"]["name"]: item["function"] for item in main.TOOLS}
        self.assertIn("list_devices", tools)
        self.assertIn("device_diagnostic", tools)
        operation_schema = tools["device_diagnostic"]["parameters"]["properties"]["operation"]
        self.assertEqual(set(operation_schema["enum"]), main.DEVICE_DIAGNOSTIC_OPERATIONS)
        self.assertNotIn("command", tools["device_diagnostic"]["parameters"]["properties"])

    def test_device_diagnostic_requires_a_valid_uuid_and_allowlisted_operation(self):
        device_id = "e8c737a1-f40d-449f-b7cc-03f930e05087"
        self.assertEqual(
            main.clean_device_diagnostic_args({"device_id": device_id, "operation": "memory.status"}),
            {"device_id": device_id, "operation": "memory.status"},
        )
        with self.assertRaisesRegex(ValueError, "valid enrolled device_id"):
            main.clean_device_diagnostic_args({"device_id": "not-a-device", "operation": "memory.status"})
        with self.assertRaisesRegex(ValueError, "read-only device diagnostics allowlist"):
            main.clean_device_diagnostic_args({"device_id": device_id, "operation": "run_shell"})


class DeviceAgentApprovalTests(unittest.IsolatedAsyncioTestCase):
    async def test_denied_device_diagnostic_does_not_create_a_job(self):
        claims = {"sub": "user-a"}
        ui = mock.AsyncMock()
        args = {"device_id": "e8c737a1-f40d-449f-b7cc-03f930e05087", "operation": "memory.status"}
        with mock.patch.object(main, "ask_approval", new=mock.AsyncMock(return_value=False)) as approval:
            with mock.patch.object(main, "run_device_diagnostic", new=mock.AsyncMock()) as run:
                result = await main.call_tool(claims, ui, "device_diagnostic", args)
        self.assertIn("user denied", result)
        approval.assert_awaited_once_with(ui, "device_diagnostic", args)
        run.assert_not_awaited()

    async def test_approved_device_diagnostic_runs_only_after_approval(self):
        claims = {"sub": "user-a"}
        ui = mock.AsyncMock()
        args = {"device_id": "e8c737a1-f40d-449f-b7cc-03f930e05087", "operation": "disk.status"}
        with mock.patch.object(main, "ask_approval", new=mock.AsyncMock(return_value=True)) as approval:
            with mock.patch.object(main, "run_device_diagnostic", new=mock.AsyncMock(return_value="diagnostic result")) as run:
                result = await main.call_tool(claims, ui, "device_diagnostic", args)
        self.assertEqual(result, "diagnostic result")
        approval.assert_awaited_once_with(ui, "device_diagnostic", args)
        run.assert_awaited_once_with(claims, args)

    async def test_device_list_returns_only_safe_device_fields(self):
        context = mock.AsyncMock()
        client = object()
        context.__aenter__.return_value = client
        rows = [{
            "id": "e8c737a1-f40d-449f-b7cc-03f930e05087",
            "name": "Shopnoltd",
            "platform": "windows",
            "status": "online",
            "executor_enabled": True,
            "shared_access": False,
            "owner_id": "private-owner-id",
            "enrollment_token": "never-return-this",
            "shared_user_ids": ["private-user"],
        }]
        with mock.patch.object(main.httpx, "AsyncClient", return_value=context):
            with mock.patch.object(main, "_device_api_request", new=mock.AsyncMock(return_value=rows)) as request:
                result = await main.list_user_devices({"_access_token": "test-token"})
        request.assert_awaited_once_with(client, {"_access_token": "test-token"}, "GET", "/api/devices")
        self.assertIn('"status": "online"', result)
        self.assertNotIn("enrollment_token", result)
        self.assertNotIn("never-return-this", result)
        self.assertNotIn("private-owner-id", result)
        self.assertNotIn("shared_user_ids", result)


if __name__ == "__main__":
    unittest.main()
