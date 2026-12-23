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

# Render's current Free instance has a 512 MiB memory ceiling. Supply a
# conservative fallback only when the operator has not configured JVM flags.
# Never overwrite a non-empty JAVA_OPTS_APPEND supplied by the deployment.
if [ -z "${JAVA_OPTS_APPEND:-}" ]; then
  export JAVA_OPTS_APPEND="-Xms64m -Xmx256m -XX:MaxMetaspaceSize=128m -XX:ReservedCodeCacheSize=48m -XX:MaxDirectMemorySize=32m -Xss512k"
  echo "Using bounded Keycloak JVM memory defaults (operator override absent)"
fi

exec /opt/keycloak/bin/kc.sh "$@"
