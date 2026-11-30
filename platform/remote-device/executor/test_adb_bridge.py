import unittest
from unittest.mock import patch

import adb_bridge


class AdbBridgeTests(unittest.TestCase):
    def test_android_info_uses_only_fixed_getprop_queries(self):
        outputs = iter([
            {"returncode": 0, "stdout": "device", "stderr": ""},
            {"returncode": 0, "stdout": "RMX3511", "stderr": ""},
            {"returncode": 0, "stdout": "realme", "stderr": ""},
            {"returncode": 0, "stdout": "13", "stderr": ""},
            {"returncode": 0, "stdout": "33", "stderr": ""},
            {"returncode": 0, "stdout": "arm64-v8a", "stderr": ""},
            {"returncode": 0, "stdout": "RE87BAL1", "stderr": ""},
        ])
        with patch.object(adb_bridge, "ADB_SERIAL", "test-serial"), patch.object(adb_bridge, "adb", side_effect=lambda args, timeout=15: next(outputs)) as run:
            result = adb_bridge.android_info()
        self.assertEqual(result["model"], "RMX3511")
        self.assertEqual(result["android_release"], "13")
        self.assertEqual(run.call_args_list[1].args[0], ["shell", "getprop", "ro.product.model"])

    def test_battery_parser_returns_only_allowlisted_fields(self):
        payload = {"returncode": 0, "stdout": "level: 63\nstatus: 3\ntemperature: 347\nsecret: ignored\n", "stderr": ""}
        with patch.object(adb_bridge, "require_device"), patch.object(adb_bridge, "adb", return_value=payload):
            result = adb_bridge.battery_info()
        self.assertEqual(result, {"level": "63", "status": "3", "temperature": "347"})

    def test_missing_explicit_serial_fails_closed(self):
        with patch.object(adb_bridge, "ADB_SERIAL", ""):
            with self.assertRaisesRegex(RuntimeError, "exact owner-authorized device serial"):
                adb_bridge.require_device()

    def test_missing_authorized_device_fails_closed(self):
        with patch.object(adb_bridge, "ADB_SERIAL", "test-serial"), patch.object(adb_bridge, "adb", return_value={"returncode": 1, "stdout": "", "stderr": "unauthorized"}):
            with self.assertRaisesRegex(RuntimeError, "No authorized ADB device"):
                adb_bridge.require_device()

    def test_bridge_registers_only_named_read_only_operations(self):
        with patch.object(adb_bridge, "require_device"), patch.object(adb_bridge.executor, "main") as run:
            adb_bridge.main()
        operations = adb_bridge.executor.OPERATIONS
        self.assertEqual(set(operations), {
            "system.info", "android.info", "android.battery",
            "android.network", "android.storage",
        })
        self.assertNotIn("shell", operations)
        self.assertNotIn("input.tap", operations)
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
