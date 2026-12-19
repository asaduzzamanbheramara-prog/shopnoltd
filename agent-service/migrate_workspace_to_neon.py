"""Dry-run-first, non-destructive migration of Render-local Agent workspace files to Neon Object Storage.

Run from the agent-service directory. By default this only reports what would be copied.
Pass --apply to upload. It never deletes local files or overwrites existing objects.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

from workspace_object_store import WorkspaceObjectStore

USER_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
WORKSPACE = Path(os.path.realpath(os.environ.get("WORKSPACE", "/workspace")))
USER_QUOTA_BYTES = int(os.environ.get("USER_QUOTA_BYTES", str(50 * 1024 * 1024)))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="upload files (default is dry-run)")
    args = parser.parse_args()

    required = ("NEON_STORAGE_ENDPOINT", "NEON_STORAGE_BUCKET",
                "NEON_STORAGE_ACCESS_KEY_ID", "NEON_STORAGE_SECRET_ACCESS_KEY")
    missing = [name for name in required if not os.environ.get(name, "").strip()]
    if missing:
        print("Missing storage settings: " + ", ".join(missing), file=sys.stderr)
        return 2
    store = WorkspaceObjectStore(
        endpoint=os.environ["NEON_STORAGE_ENDPOINT"],
        bucket=os.environ["NEON_STORAGE_BUCKET"],
        access_key=os.environ["NEON_STORAGE_ACCESS_KEY_ID"],
        secret_key=os.environ["NEON_STORAGE_SECRET_ACCESS_KEY"],
        region=os.environ.get("NEON_STORAGE_REGION", "ap-southeast-1"),
    )
    try:
        store.check()
        if not WORKSPACE.exists():
            print(f"Workspace does not exist: {WORKSPACE}")
            return 0

        planned = []
        for user_dir in sorted(WORKSPACE.iterdir()):
            if user_dir.is_symlink():
                raise RuntimeError(f"Refusing symlinked user workspace directory: {user_dir}")
            if not user_dir.is_dir():
                continue
            user = user_dir.name
            if not USER_RE.fullmatch(user):
                raise RuntimeError(f"Refusing unexpected workspace directory name: {user!r}")
            user_bytes = 0
            for path in user_dir.rglob("*"):
                if path.is_symlink():
                    raise RuntimeError(f"Refusing symlink in workspace: {path}")
                if not path.is_file():
                    continue
                relative = path.relative_to(user_dir).as_posix()
                key = store.user_key(user, relative)
                size = path.stat().st_size
                user_bytes += size
                planned.append((user, path, key, size))
            existing_bytes = store.user_size(user)
            if existing_bytes + user_bytes > USER_QUOTA_BYTES:
                raise RuntimeError(
                    f"Quota would be exceeded for user {user}: "
                    f"{existing_bytes + user_bytes} > {USER_QUOTA_BYTES}"
                )

        pending = []
        already_present = 0
        for user, path, key, expected_size in planned:
            if not store.object_exists(key):
                pending.append((user, path, key, expected_size))
                continue
            local_data = path.read_bytes()
            if len(local_data) != expected_size:
                raise RuntimeError(f"File changed while inspecting migration: {path}")
            remote_data = store.get(key)
            if hashlib.sha256(remote_data).digest() != hashlib.sha256(local_data).digest():
                raise RuntimeError(
                    f"Existing object differs from local file: {key}; "
                    "refusing overwrite. Reconcile this key manually before retrying."
                )
            already_present += 1

        # Existing matching objects already count toward quota. Only missing keys
        # add bytes, so a retry after a partial upload remains quota-safe.
        pending_by_user = {}
        for user, _, _, size in pending:
            pending_by_user[user] = pending_by_user.get(user, 0) + size
        for user, additional_bytes in pending_by_user.items():
            existing_bytes = store.user_size(user)
            if existing_bytes + additional_bytes > USER_QUOTA_BYTES:
                raise RuntimeError(
                    f"Quota would be exceeded for user {user}: "
                    f"{existing_bytes + additional_bytes} > {USER_QUOTA_BYTES}"
                )

        total = sum(size for _, _, _, size in planned)
        pending_bytes = sum(size for _, _, _, size in pending)
        print(f"Mode: {'APPLY' if args.apply else 'DRY RUN'}")
        print(f"Files: {len(planned)}; bytes: {total}; users: {len({u for u, *_ in planned})}")
        print(f"Already verified: {already_present}; pending upload: {len(pending)} files / {pending_bytes} bytes")
        if not args.apply:
            print("No objects uploaded. Re-run with --apply after reviewing this summary.")
            return 0

        uploaded = 0
        for user, path, key, expected_size in pending:
            data = path.read_bytes()
            if len(data) != expected_size:
                raise RuntimeError(f"File changed while migrating: {path}")
            store.put(key, data)
            actual_data = store.get(key)
            if hashlib.sha256(actual_data).digest() != hashlib.sha256(data).digest():
                raise RuntimeError(f"Content verification failed for {key}")
            uploaded += 1
        print(
            f"Uploaded and content-verified {uploaded} file(s); "
            f"{already_present} matching object(s) were skipped. Local files were not changed."
        )
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
