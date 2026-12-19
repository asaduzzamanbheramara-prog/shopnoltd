import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import migrate_workspace_to_neon as migration


class FakeStore:
    def __init__(self, *, existing=None, quota_size=0):
        self.objects = dict(existing or {})
        self.quota_size = quota_size
        self.uploads = []
        self.closed = False

    @staticmethod
    def user_key(user, path):
        return f"agent-workspaces/{user}/" + path

    def check(self):
        return None

    def object_exists(self, key):
        return key in self.objects

    def get(self, key):
        return self.objects[key]

    def put(self, key, data):
        self.uploads.append((key, data))
        self.objects[key] = data

    def user_size(self, user):
        prefix = f"agent-workspaces/{user}/"
        return sum(len(value) for key, value in self.objects.items() if key.startswith(prefix))

    def close(self):
        self.closed = True


class WorkspaceMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp.name)
        self.user_dir = self.workspace / "user-a"
        self.user_dir.mkdir()
        (self.user_dir / "hello.txt").write_bytes(b"hello workspace")
        self.store = FakeStore()
        self.env = {
            "NEON_STORAGE_ENDPOINT": "https://storage.example.test",
            "NEON_STORAGE_BUCKET": "private-assets",
            "NEON_STORAGE_ACCESS_KEY_ID": "test-access",
            "NEON_STORAGE_SECRET_ACCESS_KEY": "test-secret",
        }
        self.patches = [
            patch.object(migration, "WORKSPACE", self.workspace),
            patch.dict("os.environ", self.env, clear=False),
            patch.object(migration, "WorkspaceObjectStore", return_value=self.store),
        ]
        for item in self.patches:
            item.start()
        self.argv_patch = patch("sys.argv", ["migrate_workspace_to_neon.py"])
        self.argv_patch.start()

    def tearDown(self):
        self.argv_patch.stop()
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def run_main(self, *args):
        with patch("sys.argv", ["migrate_workspace_to_neon.py", *args]):
            output = io.StringIO()
            with redirect_stdout(output):
                code = migration.main()
        return code, output.getvalue()

    def test_default_dry_run_does_not_upload_or_change_local_file(self):
        source = self.user_dir / "hello.txt"
        before = source.read_bytes()

        code, output = self.run_main()

        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", output)
        self.assertEqual(self.store.uploads, [])
        self.assertEqual(source.read_bytes(), before)
        self.assertTrue(self.store.closed)

    def test_apply_uploads_and_verifies_readback_without_deleting_local_file(self):
        source = self.user_dir / "hello.txt"

        code, output = self.run_main("--apply")

        key = "agent-workspaces/user-a/hello.txt"
        self.assertEqual(code, 0)
        self.assertIn("content-verified 1 file", output)
        self.assertEqual(self.store.objects[key], b"hello workspace")
        self.assertEqual(self.store.uploads, [(key, b"hello workspace")])
        self.assertTrue(source.exists())
        self.assertTrue(self.store.closed)

    def test_matching_existing_object_is_verified_and_skipped_on_retry(self):
        key = "agent-workspaces/user-a/hello.txt"
        self.store.objects[key] = b"hello workspace"

        code, output = self.run_main("--apply")

        self.assertEqual(code, 0)
        self.assertIn("Already verified: 1", output)
        self.assertEqual(self.store.uploads, [])

    def test_different_existing_object_is_never_overwritten(self):
        key = "agent-workspaces/user-a/hello.txt"
        self.store.objects[key] = b"other content"

        with self.assertRaisesRegex(RuntimeError, "refusing overwrite"):
            self.run_main("--apply")

        self.assertEqual(self.store.uploads, [])
        self.assertEqual(self.store.objects[key], b"other content")

    def test_pending_upload_quota_includes_existing_remote_objects(self):
        self.store.objects["agent-workspaces/user-a/other.bin"] = b"x" * (migration.USER_QUOTA_BYTES - 5)

        with self.assertRaisesRegex(RuntimeError, "Quota would be exceeded"):
            self.run_main("--apply")

        self.assertEqual(self.store.uploads, [])

    def test_refuses_symlinked_files(self):
        target = self.workspace / "outside.txt"
        target.write_text("outside", encoding="utf-8")
        link = self.user_dir / "linked.txt"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not supported in this test environment")

        with self.assertRaisesRegex(RuntimeError, "Refusing symlink"):
            self.run_main()

        self.assertEqual(self.store.uploads, [])

    def test_existing_remote_data_is_counted_only_once_on_retry(self):
        key = "agent-workspaces/user-a/hello.txt"
        self.store.objects[key] = b"hello workspace"
        # A verified existing object contributes no additional pending bytes.
        code, _ = self.run_main("--apply")
        self.assertEqual(code, 0)
        self.assertEqual(self.store.user_size("user-a"), len(b"hello workspace"))
        self.assertEqual(self.store.uploads, [])


    def test_partial_upload_failure_can_resume_without_overwriting_verified_objects(self):
        (self.user_dir / "z-last.txt").write_bytes(b"second file")
        original_put = self.store.put
        attempts = {"count": 0}

        def fail_on_second_upload(key, data):
            attempts["count"] += 1
            if attempts["count"] == 2:
                raise RuntimeError("simulated transient upload failure")
            original_put(key, data)

        self.store.put = fail_on_second_upload
        with self.assertRaisesRegex(RuntimeError, "simulated transient upload failure"):
            self.run_main("--apply")

        first_key = "agent-workspaces/user-a/hello.txt"
        second_key = "agent-workspaces/user-a/z-last.txt"
        self.assertEqual(self.store.objects[first_key], b"hello workspace")
        self.assertNotIn(second_key, self.store.objects)

        # A retry verifies and skips the first object, then uploads the missing key.
        self.store.put = original_put
        code, output = self.run_main("--apply")

        self.assertEqual(code, 0)
        self.assertIn("Already verified: 1", output)
        self.assertEqual(self.store.objects[second_key], b"second file")
        self.assertEqual(
            self.store.uploads,
            [(first_key, b"hello workspace"), (second_key, b"second file")],
        )


if __name__ == "__main__":
    unittest.main()
