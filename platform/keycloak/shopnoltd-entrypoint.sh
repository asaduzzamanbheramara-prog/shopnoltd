#!/bin/sh
set -eu

# Keep JVM heap bounded on small containers without overwriting an explicit
# operator-provided heap policy. Render's Keycloak service has a 512 MiB limit;
# leave room for metaspace, direct buffers, TLS, threads and native allocations.
case " ${JAVA_OPTS_APPEND:-} " in
  *" -Xmx"*|*" -XX:InitialRAMPercentage="*|*" -XX:InitialRAMPercentage "*|*" -XX:MaxRAMPercentage="*|*" -XX:MaxRAMPercentage "*)
    echo "Using configured Keycloak JVM heap limits"
    ;;
  *)
    JAVA_OPTS_APPEND="${JAVA_OPTS_APPEND:+${JAVA_OPTS_APPEND} }-XX:InitialRAMPercentage=20.0 -XX:MaxRAMPercentage=55.0"
    export JAVA_OPTS_APPEND
    echo "Applied container-aware Keycloak heap defaults (20% initial, 55% max)"
    ;;
esac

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
