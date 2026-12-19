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
