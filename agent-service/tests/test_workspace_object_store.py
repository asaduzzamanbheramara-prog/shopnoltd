import unittest
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError

from workspace_object_store import WorkspaceObjectStore


class WorkspaceObjectStoreTests(unittest.TestCase):
    def make_store(self):
        with patch("workspace_object_store.boto3.client") as factory:
            client = MagicMock()
            factory.return_value = client
            store = WorkspaceObjectStore(
                endpoint="https://storage.example.test",
                bucket="private-assets",
                access_key="access",
                secret_key="secret",
                region="ap-southeast-1",
            )
        return store, client

    def test_user_key_is_scoped_and_normalizes_safe_relative_path(self):
        store, _ = self.make_store()
        self.assertEqual(
            store.user_key("user_123", "docs/./notes.txt"),
            "agent-workspaces/user_123/docs/notes.txt",
        )
        self.assertEqual(store.user_key("user_123", "."), "agent-workspaces/user_123/")

    def test_rejects_invalid_user_and_path_traversal(self):
        store, _ = self.make_store()
        for user in ("", "../admin", "user/name", "x" * 65):
            with self.subTest(user=user), self.assertRaises(ValueError):
                store.user_key(user, "file.txt")
        for path in ("../secret", "a/../../secret", "/absolute", r"a\\b", "bad\x00name"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                store.user_key("user-a", path)

    def test_check_uses_private_bucket_head_request(self):
        store, client = self.make_store()
        store.check()
        client.head_bucket.assert_called_once_with(Bucket="private-assets")

    def test_put_and_get_use_object_api_and_close_response_body(self):
        store, client = self.make_store()
        body = MagicMock()
        body.read.return_value = b"payload"
        client.get_object.return_value = {"Body": body}

        store.put("agent-workspaces/user-a/file.txt", b"payload")
        self.assertEqual(store.get("agent-workspaces/user-a/file.txt"), b"payload")
        client.put_object.assert_called_once_with(
            Bucket="private-assets", Key="agent-workspaces/user-a/file.txt", Body=b"payload"
        )
        body.close.assert_called_once()

    def test_put_rejects_directory_key(self):
        store, client = self.make_store()
        with self.assertRaisesRegex(ValueError, "file path"):
            store.put("agent-workspaces/user-a/", b"")
        client.put_object.assert_not_called()

    def test_object_size_and_exists_distinguish_missing_from_forbidden(self):
        store, client = self.make_store()
        missing = ClientError({"Error": {"Code": "404"}}, "HeadObject")
        client.head_object.side_effect = [missing, missing]
        self.assertEqual(store.object_size("key"), 0)
        self.assertFalse(store.object_exists("key"))

        denied = ClientError({"Error": {"Code": "403"}}, "HeadObject")
        client.head_object.side_effect = denied
        with self.assertRaises(ClientError):
            store.object_exists("key")

    def test_user_size_paginates_all_objects(self):
        store, client = self.make_store()
        client.list_objects_v2.side_effect = [
            {"Contents": [{"Size": 10}, {"Size": 20}], "IsTruncated": True, "NextContinuationToken": "next"},
            {"Contents": [{"Size": 7}], "IsTruncated": False},
        ]
        self.assertEqual(store.user_size("user-a"), 37)
        self.assertEqual(client.list_objects_v2.call_count, 2)
        self.assertEqual(client.list_objects_v2.call_args_list[1].kwargs["ContinuationToken"], "next")

    def test_list_user_files_only_returns_files_in_requested_user_namespace(self):
        store, client = self.make_store()
        client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "agent-workspaces/user-a/docs/a.txt"},
                {"Key": "agent-workspaces/user-a/docs/"},
                {"Key": "agent-workspaces/user-ab/docs/other.txt"},
            ],
            "IsTruncated": False,
        }
        self.assertEqual(
            store.list_user_files("user-a", "agent-workspaces/user-a/docs/"),
            ["docs/a.txt"],
        )

    def test_close_closes_s3_client(self):
        store, client = self.make_store()
        store.close()
        client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
