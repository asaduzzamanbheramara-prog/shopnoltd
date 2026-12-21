#!/bin/sh
set -eu

# One-time Keycloak bootstrap-admin recovery. Enable only while every Keycloak
# instance is stopped; disable the Render env flag immediately after recovery.
if [ "${KC_BOOTSTRAP_ADMIN_RECOVERY:-false}" = "true" ]; then
  echo "Running one-time Keycloak bootstrap admin recovery"
  /opt/keycloak/bin/kc.sh bootstrap-admin user \
    --username:env KC_BOOTSTRAP_ADMIN_USERNAME \
    --password:env KC_BOOTSTRAP_ADMIN_PASSWORD \
    --no-prompt
fi

exec /opt/keycloak/bin/kc.sh "$@"
