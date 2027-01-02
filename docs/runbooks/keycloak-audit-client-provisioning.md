# Keycloak audit client: operator provisioning and verification

This is a separate, privileged operator procedure. The scheduled **read-only audit workflow does not provision, repair, rotate, or delete** the client, its role mappings, or its Kubernetes Secret.

## Scope and prerequisites

- Target realm: `shopnoltd` unless the repository's `KEYCLOAK_REALM` Actions variable explicitly selects another realm.
- Namespace: `shopno-identity`.
- Required Kubernetes Secret: `shopnoltd-keycloak-audit-client`.
- Required Secret data keys: `client-id` and `client-secret`.
- Required client ID: `shopnoltd-keycloak-readiness-audit`.
- Required realm-management client roles: exactly `view-users`, `query-users`, and `view-realm`.

Only an authorized Keycloak and Kubernetes operator should perform these steps. Use the approved privileged-access process, record the change in the organization's change log, and schedule it in an approved maintenance window. Do not place credentials in Git, issue comments, chat, CI variables, shell history, screenshots, or logs.

## Provision or inspect the confidential client

In the Keycloak Admin Console, select the target realm and open **Clients**.

1. Find the client with ID `shopnoltd-keycloak-readiness-audit`. If it does not exist, create a new OpenID Connect client with that exact Client ID.
2. Set **Client authentication** to **On** (confidential client).
3. Enable **Service accounts roles**.
4. Disable Standard flow, Direct access grants, Implicit flow, and device/CIBA flows if shown. Do not configure browser redirect URIs or web origins; this client is only for client credentials.
5. Save, then inspect the **Service account roles** tab for the dedicated service-account user.
6. Under the `realm-management` client role selector, assign only `view-users`, `query-users`, and `view-realm` for this audit purpose. Do not assign `realm-admin`, `manage-users`, `manage-clients`, `manage-realm`, `impersonation`, or any other administrative role.
7. Inspect effective/composite role mappings, including realm-level mappings and mappings inherited from groups or composite roles. The dedicated service account must not inherit broader administrative permissions through another path. Remove unintended grants only through a separately reviewed change.
8. Review the client's scope mappings and service-account role scope so the issued access token contains the required three realm-management roles and no administrative role claims. Do not broaden client scopes as a shortcut.

If the effective grants cannot be proven least-privilege, stop. Do not create the Kubernetes Secret or enable the audit until the role configuration is corrected and reviewed.

## Store the client credentials in Kubernetes

1. Generate or rotate the confidential client secret through the Keycloak Admin Console's credential controls.
2. Store the exact client ID and newly issued secret in the approved secret-management workflow for the `shopno-identity` namespace, creating/updating Secret `shopnoltd-keycloak-audit-client` with data keys `client-id` and `client-secret`.
3. Restrict Secret read access to the trusted self-hosted runner identity and the minimum required operators. Confirm no broad namespace/service-account read permissions were added.
4. Verify Secret type, namespace, key names, ownership, encryption-at-rest policy, and RBAC without printing or exporting Secret values. Never attach Secret YAML or decoded values to a ticket or CI artifact.
5. Record only the change reference, operator, timestamp, and non-secret Secret metadata in the change log.

Do not use the audit workflow to perform this provisioning. The workflow deliberately reads the pre-existing Secret and fails closed when it is missing or invalid.

## Bounded verification before enabling the scheduled audit

1. Confirm the Keycloak client is enabled and client-credentials authentication is enabled.
2. Using the approved secure operator environment, request one client-credentials token without echoing the secret or token.
3. Decode claims only in-memory in the trusted environment and verify:
   - `iss` is the exact configured realm issuer;
   - `azp` is `shopnoltd-keycloak-readiness-audit`;
   - `exp` is in the future;
   - `resource_access.realm-management.roles` contains exactly `view-users`, `query-users`, and `view-realm`;
   - no prohibited built-in administrative roles are present in realm or client role claims.
4. Separately inspect Keycloak's effective role mappings. Token claims are not a substitute for reviewing inherited/composite grants or arbitrary custom permissions.
5. From the trusted runner, perform one bounded read-only request against the target realm's users endpoint with the dedicated token. Do not enumerate customer records during this smoke test. Confirm the response is successful and do not log the token, response body, or personal data.
6. Only after all checks pass should an authorized operator manually dispatch the read-only audit workflow. Review artifact access and retention before relying on its pseudonymous account report.

## Rotation, rollback, and stop conditions

- Rotate the client secret only through the approved secret-management process. Update the Kubernetes Secret atomically and then repeat the bounded token smoke.
- If token issuance fails, role claims differ, inherited grants are unclear, Secret RBAC is too broad, or the read-only endpoint check fails, stop and keep the scheduled audit disabled or failing closed; do not fall back to a master-realm admin password or bootstrap credential.
- For rollback, disable the dedicated client or revoke its service-account grants through an approved Keycloak change, then remove the Kubernetes Secret through the approved secret-management process. Preserve audit/change records; do not delete unrelated identity resources.
- This runbook does not authorize production changes by itself. It is an operator checklist and requires the normal owner/change approval.

## Important implementation limits

The workflow's Python helper checks token payload claims but does **not** independently verify the JWT signature. The helper's role checks also cannot prove the absence of every arbitrary custom permission or hidden effective grant. Signature validation and effective role-mapping review remain separate operator responsibilities.
