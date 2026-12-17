import importlib.util
import os
import json
import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from fastapi import HTTPException
from starlette.requests import Request


REPO = Path(__file__).resolve().parents[4]
CONFIGMAP = REPO / "k8s/services/remote-device/registry-configmap-v4.yaml"


class RegistryEnrollmentSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory(prefix="shopno-registry-tests-")
        os.environ["DATA_DIR"] = cls.temp_dir.name
        os.environ["REGISTRY_CONTROL_TOKEN"] = "ci-only-registry-control-token"
        config = yaml.safe_load(CONFIGMAP.read_text(encoding="utf-8"))
        source = config["data"]["app.py"]
        cls.module = type("RegistryModule", (), {})()
        exec(compile(source, str(CONFIGMAP) + ":app.py", "exec"), cls.module.__dict__)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()
        os.environ.pop("DATA_DIR", None)
        os.environ.pop("REGISTRY_CONTROL_TOKEN", None)

    def setUp(self):
        self.module = self.__class__.module
        self.module.save_devices([])
        self.module.save_jobs([])
        self.module.save_nonces({})

    def control_request(self):
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [(b"x-shopnoltd-control-token", b"ci-only-registry-control-token")],
            "server": ("test", 80),
            "client": ("test", 1234),
        })

    def new_device(self):
        return self.module.create_device(
            self.module.DeviceCreate(name="CI test device", platform="windows", owner_id="ci-user")
        )

    def test_new_enrollment_token_is_hashed_and_expires(self):
        created = self.new_device()
        stored = self.module.load_devices()[0]
        self.assertNotIn("enrollment_token", stored)
        self.assertEqual(
            stored["enrollment_token_hash"],
            self.module.hashlib.sha256(created.enrollment_token.encode()).hexdigest(),
        )
        expiry = datetime.fromisoformat(stored["enrollment_token_expires_at"])
        self.assertGreater(expiry, datetime.now(timezone.utc))
        self.assertLessEqual(expiry, datetime.now(timezone.utc) + timedelta(minutes=21))

    def test_successful_enrollment_consumes_token_and_replay_is_rejected(self):
        created = self.new_device()
        request = self.module.ExecutorEnroll(
            enrollment_token=created.enrollment_token,
            hostname="ci-host",
            platform="windows",
        )
        result = self.module.executor_enroll(created.id, request)
        self.assertTrue(result["secret"])
        stored = self.module.load_devices()[0]
        self.assertIsNone(stored.get("enrollment_token_hash"))
        self.assertIsNone(stored.get("enrollment_token_expires_at"))
        with self.assertRaises(HTTPException) as caught:
            self.module.executor_enroll(created.id, request)
        self.assertEqual(caught.exception.status_code, 409)

    def test_expired_token_is_rejected(self):
        created = self.new_device()
        stored = self.module.load_devices()
        stored[0]["enrollment_token_expires_at"] = (
            datetime.now(timezone.utc) - timedelta(seconds=1)
        ).isoformat()
        self.module.save_devices(stored)
        request = self.module.ExecutorEnroll(
            enrollment_token=created.enrollment_token,
            hostname="ci-host",
            platform="windows",
        )
        with self.assertRaises(HTTPException) as caught:
            self.module.executor_enroll(created.id, request)
        self.assertEqual(caught.exception.status_code, 410)

    def test_legacy_plaintext_token_older_than_twenty_minutes_is_rejected(self):
        created = self.new_device()
        stored = self.module.load_devices()
        stored[0]["enrollment_token"] = created.enrollment_token
        stored[0].pop("enrollment_token_hash", None)
        stored[0].pop("enrollment_token_expires_at", None)
        stored[0]["created_at"] = (
            datetime.now(timezone.utc) - timedelta(minutes=21)
        ).isoformat()
        self.module.save_devices(stored)
        request = self.module.ExecutorEnroll(
            enrollment_token=created.enrollment_token,
            hostname="ci-host",
            platform="windows",
        )
        with self.assertRaises(HTTPException) as caught:
            self.module.executor_enroll(created.id, request)
        self.assertEqual(caught.exception.status_code, 410)

    def test_regenerate_replaces_legacy_token_with_hashed_expiring_token(self):
        created = self.new_device()
        stored = self.module.load_devices()
        stored[0]["enrollment_token"] = "old-legacy-token-value"
        stored[0].pop("enrollment_token_hash", None)
        stored[0].pop("enrollment_token_expires_at", None)
        self.module.save_devices(stored)
        result = self.module.regenerate_enrollment_token(created.id, self.control_request())
        stored = self.module.load_devices()[0]
        self.assertNotIn("enrollment_token", stored)
        self.assertEqual(
            stored["enrollment_token_hash"],
            self.module.hashlib.sha256(result["enrollment_token"].encode()).hexdigest(),
        )
        self.assertEqual(result["expires_in_seconds"], 1200)

    def test_stale_executor_is_reported_offline(self):
        created = self.new_device()
        self.module.executor_enroll(
            created.id,
            self.module.ExecutorEnroll(
                enrollment_token=created.enrollment_token,
                hostname="ci-host",
                platform="windows",
            ),
        )
        stored = self.module.load_devices()
        stored[0]["executor_last_seen"] = (
            datetime.now(timezone.utc) - timedelta(minutes=5)
        ).isoformat()
        self.module.save_devices(stored)
        self.assertEqual(self.module.public_device(stored[0]).status, "offline")

    def test_executor_status_does_not_fall_back_to_generic_last_seen(self):
        created = self.new_device()
        self.module.executor_enroll(
            created.id,
            self.module.ExecutorEnroll(
                enrollment_token=created.enrollment_token,
                hostname="ci-host",
                platform="windows",
            ),
        )
        stored = self.module.load_devices()
        stored[0]["executor_last_seen"] = None
        stored[0]["last_seen"] = datetime.now(timezone.utc).isoformat()
        self.module.save_devices(stored)
        self.assertEqual(self.module.public_device(stored[0]).status, "offline")

    def test_executor_heartbeat_rejects_far_future_timestamp(self):
        created = self.new_device()
        self.module.executor_enroll(
            created.id,
            self.module.ExecutorEnroll(
                enrollment_token=created.enrollment_token,
                hostname="ci-host",
                platform="windows",
            ),
        )
        stored = self.module.load_devices()
        stored[0]["executor_last_seen"] = (
            datetime.now(timezone.utc) + timedelta(seconds=31)
        ).isoformat()
        self.module.save_devices(stored)
        self.assertEqual(self.module.public_device(stored[0]).status, "offline")

    def test_executor_heartbeat_allows_small_clock_skew(self):
        created = self.new_device()
        self.module.executor_enroll(
            created.id,
            self.module.ExecutorEnroll(
                enrollment_token=created.enrollment_token,
                hostname="ci-host",
                platform="windows",
            ),
        )
        stored = self.module.load_devices()
        stored[0]["executor_last_seen"] = (
            datetime.now(timezone.utc) + timedelta(seconds=20)
        ).isoformat()
        self.module.save_devices(stored)
        self.assertEqual(self.module.public_device(stored[0]).status, "online")

    def test_executor_heartbeat_rejects_naive_and_malformed_timestamps(self):
        created = self.new_device()
        self.module.executor_enroll(
            created.id,
            self.module.ExecutorEnroll(
                enrollment_token=created.enrollment_token,
                hostname="ci-host",
                platform="windows",
            ),
        )
        for timestamp in ("2026-12-16T12:00:00", "not-a-timestamp"):
            stored = self.module.load_devices()
            stored[0]["executor_last_seen"] = timestamp
            self.module.save_devices(stored)
            self.assertEqual(self.module.public_device(stored[0]).status, "offline")


    def test_pairing_session_secret_is_hashed_and_single_use(self):
        created = self.new_device()
        result = self.module.create_pairing_session(
            created.id,
            self.module.PairingCreate(platform="windows", created_by="ci-user"),
            self.control_request(),
        )
        stored = self.module.load_devices()[0]
        pairing = stored["pairing_session"]
        self.assertNotIn("pairing_secret", pairing)
        self.assertEqual(pairing["secret_hash"], self.module.hashlib.sha256(result["pairing_secret"].encode()).hexdigest())
        consumed = self.module.consume_pairing_session(
            self.module.PairingConsume(device_id=created.id, pairing_secret=result["pairing_secret"], hostname="ci-host", platform="windows")
        )
        self.assertTrue(consumed["enrollment_token"])
        self.assertEqual(self.module.load_devices()[0]["pairing_session"]["status"], "consumed")
        with self.assertRaises(HTTPException) as caught:
            self.module.consume_pairing_session(
                self.module.PairingConsume(device_id=created.id, pairing_secret=result["pairing_secret"], hostname="ci-host", platform="windows")
            )
        self.assertEqual(caught.exception.status_code, 401)

    def test_pairing_rejects_wrong_device_without_consuming_session(self):
        created = self.new_device()
        other = self.module.create_device(
            self.module.DeviceCreate(name="Other CI device", platform="windows", owner_id="ci-user")
        )
        result = self.module.create_pairing_session(
            created.id,
            self.module.PairingCreate(platform="windows", created_by="ci-user"),
            self.control_request(),
        )
        with self.assertRaises(HTTPException) as caught:
            self.module.consume_pairing_session(
                self.module.PairingConsume(device_id=other.id, pairing_secret=result["pairing_secret"], hostname="ci-host", platform="windows")
            )
        self.assertEqual(caught.exception.status_code, 403)
        consumed = self.module.consume_pairing_session(
            self.module.PairingConsume(device_id=created.id, pairing_secret=result["pairing_secret"], hostname="ci-host", platform="windows")
        )
        self.assertEqual(consumed["device_id"], created.id)

    def test_pairing_rejects_platform_mismatch(self):
        created = self.new_device()
        result = self.module.create_pairing_session(
            created.id,
            self.module.PairingCreate(platform="windows", created_by="ci-user"),
            self.control_request(),
        )
        with self.assertRaises(HTTPException) as caught:
            self.module.consume_pairing_session(
                self.module.PairingConsume(device_id=created.id, pairing_secret=result["pairing_secret"], hostname="ci-host", platform="android")
            )
        self.assertEqual(caught.exception.status_code, 403)

    def test_pairing_expiry_and_revocation_are_enforced(self):
        created = self.new_device()
        result = self.module.create_pairing_session(
            created.id,
            self.module.PairingCreate(platform="windows", created_by="ci-user"),
            self.control_request(),
        )
        stored = self.module.load_devices()
        stored[0]["pairing_session"]["expires_at"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        self.module.save_devices(stored)
        with self.assertRaises(HTTPException) as caught:
            self.module.consume_pairing_session(
                self.module.PairingConsume(device_id=created.id, pairing_secret=result["pairing_secret"], hostname="ci-host", platform="windows")
            )
        self.assertEqual(caught.exception.status_code, 410)

        created2 = self.new_device()
        result2 = self.module.create_pairing_session(
            created2.id,
            self.module.PairingCreate(platform="windows", created_by="ci-user"),
            self.control_request(),
        )
        revoked = self.module.revoke_pairing_session(created2.id, self.control_request())
        self.assertEqual(revoked["status"], "revoked")
        with self.assertRaises(HTTPException) as caught2:
            self.module.consume_pairing_session(
                self.module.PairingConsume(device_id=created2.id, pairing_secret=result2["pairing_secret"], hostname="ci-host", platform="windows")
            )
        self.assertEqual(caught2.exception.status_code, 401)

    def browser_device(self):
        return self.module.create_device(
            self.module.DeviceCreate(name="CI browser profile", platform="browser", owner_id="ci-user")
        )

    def json_request(self, payload, control=False):
        body = json.dumps(payload).encode("utf-8")
        sent = False
        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.request", "body": b"", "more_body": False}
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return Request({
            "type": "http", "http_version": "1.1", "method": "POST",
            "scheme": "https", "path": "/", "raw_path": b"/",
            "query_string": b"", "headers": [(b"content-type", b"application/json")] + ([(b"x-shopnoltd-control-token", b"ci-only-registry-control-token")] if control else []),
            "server": ("test", 443), "client": ("test", 1234),
        }, receive=receive)

    def test_browser_session_pairing_is_profile_bound_hashed_and_single_use(self):
        created = self.browser_device()
        pairing = asyncio.run(self.module.create_browser_session_pairing(created.id, self.json_request({"session_mode": "fixed"}, control=True)))
        stored = self.module.load_devices()[0]
        self.assertEqual(stored["browser_session_pairing"]["secret_hash"], self.module.hashlib.sha256(pairing["pairing_secret"].encode()).hexdigest())
        self.assertNotIn("pairing_secret", stored["browser_session_pairing"])
        result = asyncio.run(self.module.consume_browser_session(self.json_request({"device_id": created.id, "pairing_secret": pairing["pairing_secret"]})))
        self.assertTrue(result["session_token"])
        stored = self.module.load_devices()[0]
        self.assertNotIn("session_token", stored["browser_session"])
        self.assertEqual(stored["browser_session"]["token_hash"], self.module.hashlib.sha256(result["session_token"].encode()).hexdigest())
        self.assertIsNone(stored["browser_session_pairing"]["secret_hash"])
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(self.module.consume_browser_session(self.json_request({"device_id": created.id, "pairing_secret": pairing["pairing_secret"]})))
        self.assertEqual(caught.exception.status_code, 401)

    def test_browser_session_heartbeat_and_revocation(self):
        created = self.browser_device()
        pairing = asyncio.run(self.module.create_browser_session_pairing(created.id, self.json_request({"session_mode": "renewable"}, control=True)))
        result = asyncio.run(self.module.consume_browser_session(self.json_request({"device_id": created.id, "pairing_secret": pairing["pairing_secret"]})))
        self.assertEqual(result["session_mode"], "renewable")
        heartbeat = Request({
            "type": "http", "http_version": "1.1", "method": "POST", "scheme": "https",
            "path": "/", "raw_path": b"/", "query_string": b"",
            "headers": [(b"authorization", ("Bearer " + result["session_token"]).encode())],
            "server": ("test", 443), "client": ("test", 1234),
        })
        before = self.module.load_devices()[0]["browser_session"]["expires_at"]
        heartbeat_result = self.module.browser_session_heartbeat(heartbeat)
        self.assertEqual(heartbeat_result["status"], "connected")
        self.assertEqual(heartbeat_result["session_mode"], "renewable")
        after = self.module.load_devices()[0]["browser_session"]["expires_at"]
        self.assertGreaterEqual(datetime.fromisoformat(after), datetime.fromisoformat(before))
        self.assertEqual(self.module.public_device(self.module.load_devices()[0]).browser_session_status, "connected")
        self.assertEqual(self.module.revoke_browser_session(created.id, self.control_request())["status"], "revoked")
        with self.assertRaises(HTTPException) as caught:
            self.module.browser_session_heartbeat(heartbeat)
        self.assertEqual(caught.exception.status_code, 401)

    def test_browser_session_pairing_rejects_non_browser_devices(self):
        created = self.new_device()
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(self.module.create_browser_session_pairing(created.id, self.json_request({"session_mode": "fixed"}, control=True)))
        self.assertEqual(caught.exception.status_code, 409)

    def test_browser_profile_cannot_be_linked_to_meshcentral(self):
        created = self.module.create_device(
            self.module.DeviceCreate(name="Browser profile", platform="browser", owner_id="ci-user")
        )
        with self.assertRaises(HTTPException) as caught:
            self.module.link_meshcentral(
                created.id,
                self.module.MeshCentralLink(meshcentral_node_id="ci-mesh-node"),
                self.control_request(),
            )
        self.assertEqual(caught.exception.status_code, 409)
        stored = self.module.load_devices()[0]
        self.assertIsNone(stored.get("meshcentral_node_id"))

    def test_delete_requires_authenticated_gateway(self):
        created = self.new_device()
        unauthenticated = Request({
            "type": "http", "http_version": "1.1", "method": "DELETE",
            "scheme": "http", "path": "/", "raw_path": b"/",
            "query_string": b"", "headers": [],
            "server": ("test", 80), "client": ("test", 1234),
        })
        with self.assertRaises(HTTPException) as caught:
            self.module.delete_device(created.id, unauthenticated)
        self.assertEqual(caught.exception.status_code, 401)
        self.assertEqual(len(self.module.load_devices()), 1)

    def test_authenticated_gateway_can_delete_device(self):
        created = self.new_device()
        result = self.module.delete_device(created.id, self.control_request())
        self.assertTrue(result["ok"])
        self.assertEqual(self.module.load_devices(), [])


if __name__ == "__main__":
    unittest.main()
