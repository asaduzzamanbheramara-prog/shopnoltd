"""Optional durable per-user workspace backed by Neon S3-compatible object storage."""
from __future__ import annotations

import posixpath
import re

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


class WorkspaceObjectStore:
    def __init__(self, *, endpoint: str, bucket: str, access_key: str, secret_key: str, region: str):
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def check(self) -> None:
        self.client.head_bucket(Bucket=self.bucket)

    @staticmethod
    def _safe_relative(path: str) -> str:
        raw = str(path or ".")
        if "\x00" in raw or "\\" in raw or raw.startswith("/"):
            raise ValueError("invalid workspace path")
        parts = raw.split("/")
        if any(part == ".." for part in parts):
            raise ValueError("path escapes workspace")
        clean = posixpath.normpath(raw)
        if clean in ("", "."):
            return ""
        if clean == ".." or clean.startswith("../"):
            raise ValueError("path escapes workspace")
        return clean

    def user_key(self, user: str, path: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", user):
            raise ValueError("bad user id")
        relative = self._safe_relative(path)
        return f"agent-workspaces/{user}/" + (relative if relative else "")

    def _objects(self, prefix: str):
        token = None
        while True:
            args = {"Bucket": self.bucket, "Prefix": prefix}
            if token:
                args["ContinuationToken"] = token
            page = self.client.list_objects_v2(**args)
            yield from page.get("Contents", [])
            if not page.get("IsTruncated"):
                break
            token = page.get("NextContinuationToken")

    def user_size(self, user: str) -> int:
        prefix = self.user_key(user, ".")
        return sum(int(item.get("Size", 0)) for item in self._objects(prefix))

    def object_size(self, key: str) -> int:
        try:
            response = self.client.head_object(Bucket=self.bucket, Key=key)
            return int(response.get("ContentLength", 0))
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return 0
            raise

    def object_exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise

    def put(self, key: str, data: bytes) -> None:
        if key.endswith("/"):
            raise ValueError("file path is required")
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)

    def get(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        try:
            return response["Body"].read()
        finally:
            response["Body"].close()

    def list_user_files(self, user: str, prefix: str) -> list[str]:
        base = self.user_key(user, ".")
        results = []
        for item in self._objects(prefix):
            key = item.get("Key", "")
            if key.startswith(base) and not key.endswith("/"):
                results.append(key[len(base):])
        return sorted(results)

    def close(self) -> None:
        self.client.close()
