#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="${HOME}/.config/shopnoltd"
CONFIG_PATH="${CONFIG_DIR}/android-adb-bridge.json"
GATEWAY_URL="${SHOPNOLTD_GATEWAY_URL:-https://devices.shopnoltd.dpdns.org}"
ADB_DEFAULT="$(command -v adb.exe || command -v adb || true)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required in WSL. No package will be installed automatically." >&2
  exit 1
fi
if [[ -e "$CONFIG_PATH" ]]; then
  echo "Bridge config already exists at $CONFIG_PATH; refusing to overwrite credentials." >&2
  exit 1
fi

read -r -p "Shopnoltd Android device ID: " DEVICE_ID
read -r -p "Owner-authorized ADB serial (exact value from adb devices -l): " ADB_SERIAL
read -r -p "ADB executable path [${ADB_DEFAULT:-adb}]: " ADB_PATH
ADB_PATH="${ADB_PATH:-${ADB_DEFAULT:-adb}}"
read -r -s -p "One-time Shopnoltd enrollment token (input hidden): " ENROLLMENT_TOKEN
printf '\n'

if [[ -z "$DEVICE_ID" || -z "$ADB_SERIAL" || -z "$ENROLLMENT_TOKEN" ]]; then
  echo "Device ID, exact ADB serial and one-time enrollment token are required." >&2
  exit 1
fi

mkdir -p "$CONFIG_DIR"
chmod 700 "$CONFIG_DIR"
export SHOPNOLTD_EXECUTOR_CONFIG="$CONFIG_PATH"
export SHOPNOLTD_ADB_PATH="$ADB_PATH"
export SHOPNOLTD_ADB_SERIAL="$ADB_SERIAL"
export SHOPNOLTD_GATEWAY_URL="$GATEWAY_URL"
export SHOPNOLTD_BRIDGE_DEVICE_ID="$DEVICE_ID"
export SHOPNOLTD_ENROLLMENT_TOKEN="$ENROLLMENT_TOKEN"
unset ENROLLMENT_TOKEN

python3 - <<'PY'
import json
import os
from pathlib import Path

path = Path(os.environ["SHOPNOLTD_EXECUTOR_CONFIG"])
config = {
    "gateway_url": os.environ["SHOPNOLTD_GATEWAY_URL"],
    "device_id": os.environ["SHOPNOLTD_BRIDGE_DEVICE_ID"],
    "enrollment_token": os.environ["SHOPNOLTD_ENROLLMENT_TOKEN"],
}
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as handle:
    json.dump(config, handle)
    handle.write("\n")
PY
unset SHOPNOLTD_ENROLLMENT_TOKEN SHOPNOLTD_BRIDGE_DEVICE_ID

echo "Starting the owner-authorized Android ADB diagnostics bridge."
echo "Keep this terminal open. Press Ctrl+C to disconnect the bridge."
python3 "$SCRIPT_DIR/adb_bridge.py"
