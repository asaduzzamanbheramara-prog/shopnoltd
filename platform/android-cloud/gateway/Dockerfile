FROM python:3.12-slim

ARG AEMU_REPO=https://github.com/google/android-emulator-container-scripts.git
ARG AEMU_REF=0654f694b46794fae4b178f1e1a17cb60c5d2d34
ARG AEMU_PROTO_REPO=https://android.googlesource.com/platform/hardware/google/aemu
ARG AEMU_PROTO_REF=863dffe2c8c7d278c918f1fc409f85d3188c691e

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BAZEL_ROOT=/opt/aemu

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        git \
        ca-certificates \
        build-essential \
        python3-dev \
        pkg-config \
        protobuf-compiler \
        libssl-dev \
        libffi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/aemu
RUN git clone --filter=blob:none --no-checkout "${AEMU_REPO}" . \
    && git fetch --depth 1 origin "${AEMU_REF}" \
    && git checkout --detach "${AEMU_REF}" \
    && git clone --filter=blob:none --no-checkout "${AEMU_PROTO_REPO}" hardware/google/aemu \
    && cd hardware/google/aemu \
    && git fetch --depth 1 origin "${AEMU_PROTO_REF}" \
    && git checkout --detach "${AEMU_PROTO_REF}" \
    && cd /opt/aemu \
    && test -f hardware/google/aemu/protos/services/emulator-controller/emulator_controller.proto \
    && test -f hardware/google/aemu/protos/services/webrtc/rtc_service_v2.proto \
    && test -f hardware/google/aemu/protos/services/webrtc/ice_config.proto \
    && sed -i 's/emulator_address = f"localhost:{emulator_port}"/emulator_address = os.getenv("EMULATOR_HOST", f"localhost:{emulator_port}")/' gateway/src/videobridge_gateway/gateway_server.py \
    && python -m pip install --upgrade pip setuptools wheel \
    && pip install --no-cache-dir "grpcio-tools>=1.60.0" \
    && pip install --no-cache-dir --no-build-isolation -e ./gateway \
    && (cd gateway && python setup.py build_py) \
    && grep -q 'os.getenv("EMULATOR_HOST"' gateway/src/videobridge_gateway/gateway_server.py \
    && python -c 'import videobridge_gateway.gateway_server'

COPY entrypoint.sh /usr/local/bin/android-cloud-gateway
RUN chmod 0755 /usr/local/bin/android-cloud-gateway \
    && useradd --system --uid 10001 --create-home gateway

USER 10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/android-cloud-gateway"]
