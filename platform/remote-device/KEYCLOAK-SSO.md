# MeshCentral + Shopnoltd Keycloak SSO

This is an opt-in configuration bridge. It does not create or rotate Keycloak
clients, credentials, MeshCentral users, node links, or production secrets.

## Required one-time identity-provider setup

Create a dedicated confidential OpenID Connect client in the existing
shopnoltd Keycloak realm. Do not change the existing shopnoltd-web or
web-portal client.

- Client ID: shopnoltd-meshcentral
- Client authentication: enabled
- Standard authorization-code flow: enabled
- Direct access grants: disabled
- Valid redirect URI: https://remote.shopnoltd.dpdns.org/auth-oidc-callback
- Web origin: https://remote.shopnoltd.dpdns.org
- Issuer: https://auth.shopnoltd.dpdns.org/realms/shopnoltd

Create the Kubernetes Secret in namespace shopno-tools without printing its
value in logs or committing it:

    kubectl -n shopno-tools create secret generic meshcentral-oidc-secret \
      --from-literal=client-id=shopnoltd-meshcentral \
      --from-literal=client-secret='<KEYCLOAK_CLIENT_SECRET>'

The deployment reads the secret only in the MeshCentral config init container.
If the secret or either key is absent, OIDC stays disabled and the existing
MeshCentral login/configuration is preserved. Do not set newAccounts=true
without an explicit account-provisioning and device-ACL design.

## Important security and product limitations

- OIDC authenticates a person; it does not prove that a MeshCentral node
  belongs to the same Shopnoltd device or grant permission to that node.
- Before enabling one-click remote control, provision/link the matching
  MeshCentral user and verify node ownership and mesh-group access server-side.
- The gateway currently accepts a supplied node ID for linking. That link path
  must be replaced by an independently verified MeshCentral API/agent identity
  check before it can safely advertise Screen Ready.
- A seamless embedded session additionally requires a securely managed
  MeshCentral login-token key and short-lived server-generated login token.
  Never put that key or a reusable MeshCentral credential in frontend code,
  URLs, browser storage, logs, or a downloadable installer.
- This patch deliberately leaves current MeshCentral users, Keycloak clients,
  PVC data, device IDs, and existing sessions untouched.

## Verification after the secret and client are configured

1. Confirm the MeshCentral login page offers “Continue with Shopnoltd”.
2. Sign in with a test account that already has a corresponding MeshCentral
   account and test access only to a device explicitly assigned to that user.
3. Confirm a different user cannot access that node.
4. Confirm the existing local MeshCentral login still works.
5. Only after those tests, implement the server-side short-lived embed-token
   flow and real video/keyboard/mouse acceptance tests.
