FROM quay.io/keycloak/keycloak:26.7.1 AS builder

ENV KC_DB=postgres
ENV KC_HEALTH_ENABLED=true
ENV KC_METRICS_ENABLED=true

RUN /opt/keycloak/bin/kc.sh build

FROM quay.io/keycloak/keycloak:26.7.1

COPY --from=builder /opt/keycloak/ /opt/keycloak/
# Render builds from platform/keycloak, so keep the declarative realm export
# inside this build context and import it on first startup. Keycloak's import
# is non-destructive for an already-existing realm.
COPY realm-shopnoltd.json /opt/keycloak/data/import/realm-shopnoltd.json
COPY themes/shopnoltd /opt/keycloak/themes/shopnoltd
COPY --chmod=755 shopnoltd-entrypoint.sh /opt/keycloak/bin/shopnoltd-entrypoint.sh

ENTRYPOINT ["/opt/keycloak/bin/shopnoltd-entrypoint.sh"]
CMD ["start","--optimized","--import-realm"]
