# Neon object storage for Agent workspace

This optional backend moves Agent workspace files out of the Render container filesystem into the existing private Neon object-storage bucket.

## Safety and activation

- Default remains `WORKSPACE_STORAGE_BACKEND=local`; no existing files are moved or deleted.
- Set `WORKSPACE_STORAGE_BACKEND=s3` only after issuing a scoped Neon credential with `storage:read` and `storage:write` on the production branch, storing its access key and secret in Render #2 environment secrets, and verifying a backup/restore path.
- Configure `NEON_STORAGE_ENDPOINT`, `NEON_STORAGE_BUCKET`, `NEON_STORAGE_ACCESS_KEY_ID`, `NEON_STORAGE_SECRET_ACCESS_KEY`, and optional `NEON_STORAGE_REGION`.
- The service verifies bucket access at startup and fails closed if the configuration is invalid.
- Shell execution must remain disabled with this backend so local shell commands cannot bypass object storage.
- Existing container-local workspace files are not automatically copied. Export/import them as a separate reviewed migration before switching the backend.
- The object key namespace is `agent-workspaces/{user_id}/...`; per-user path traversal is rejected.

## Existing workspace migration

The repository includes `migrate_workspace_to_neon.py`:

- Default invocation is a dry run; it reports file count and bytes without uploading.
- Review the dry-run output, then run with `--apply` during a controlled migration window.
- It refuses path-invalid user directories, symlinks, quota overflow, and existing objects whose content differs from the local file.
- It is resumable: matching existing objects are SHA-256 verified and skipped; missing objects are uploaded and SHA-256 read-back verified. A failed partial run can be safely retried without overwriting matching data.
- Runtime quota check + write is serialized per user within the single Render #2 process. Keep Render #2 at one instance; horizontal scaling requires a distributed quota reservation mechanism first.
- It never deletes or modifies local files.
- After migration, verify representative file reads from the Agent service before enabling `WORKSPACE_STORAGE_BACKEND=s3`.
