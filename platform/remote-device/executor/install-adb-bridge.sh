#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="${HOME}/.config/shopnoltd"
CONFIG_PATH="${CONFIG_DIR}/android-adb-bridge.json"
GATEWAY_URL="${SHOPNOLTD_GATEWAY_URL:-https://devices.shopnoltd.dpdns.org}"
ADB_DEFAULT="\${SHOPNOLTD_ADB_PATH:-$(command -v adb.exe || command -v adb || true)}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required in WSL. No package will be installed automatically." >&2
  exit 1
fi
if [[ -e "$CONFIG_PATH" ]]; then
  echo "Bridge config already exists at $CONFIG_PATH; refusing to overwrite credentials." >&2
  exit 1
fi

read -r -p "Shopnoltd Android device ID: " DEVICE_ID
ADB_SERIAL_DEFAULT="${SHOPNOLTD_ADB_SERIAL:-}"
read -r -p "Owner-authorized ADB serial [${ADB_SERIAL_DEFAULT}]: " ADB_SERIAL
ADB_SERIAL="${ADB_SERIAL:-$ADB_SERIAL_DEFAULT}"
read -r -p "ADB executable path [${ADB_DEFAULT:-adb}]: " ADB_PATH
ADB_PATH="${ADB_PATH:-${ADB_DEFAULT:-adb}}"
read -r -s -p "One-time Shopnoltd pairing code (input hidden): " PAIRING_SECRET
printf '\n'

if [[ -z "$DEVICE_ID" || -z "$ADB_SERIAL" || -z "$PAIRING_SECRET" ]]; then
  echo "Device ID, exact ADB serial and one-time pairing code are required." >&2
  exit 1
fi

# Verify the exact owner-authorized Android transport before consuming the one-time pairing code.
if ! ADB_STATE="$("$ADB_PATH" -s "$ADB_SERIAL" get-state 2>/dev/null | tr -d '\r')"; then
  echo "ADB preflight failed; the pairing code has not been consumed." >&2
  exit 1
fi
if [[ "$ADB_STATE" != "device" ]]; then
  echo "ADB target is not authorized (state: ${ADB_STATE:-unavailable}); authorize the phone and retry. Pairing code not consumed." >&2
  exit 1
fi

mkdir -p "$CONFIG_DIR"
chmod 700 "$CONFIG_DIR"
export SHOPNOLTD_EXECUTOR_CONFIG="$CONFIG_PATH"
export SHOPNOLTD_ADB_PATH="$ADB_PATH"
export SHOPNOLTD_ADB_SERIAL="$ADB_SERIAL"
export SHOPNOLTD_GATEWAY_URL="$GATEWAY_URL"
export SHOPNOLTD_BRIDGE_DEVICE_ID="$DEVICE_ID"
export SHOPNOLTD_PAIRING_SECRET="$PAIRING_SECRET"
unset PAIRING_SECRET

python3 - <<'PY'
import json
import os
import urllib.request
from pathlib import Path

path = Path(os.environ["SHOPNOLTD_EXECUTOR_CONFIG"])
if path.exists():
    raise SystemExit(f"Refusing to overwrite existing bridge credentials: {path}")
gateway = os.environ["SHOPNOLTD_GATEWAY_URL"].rstrip("/")
payload = json.dumps({
    "device_id": os.environ["SHOPNOLTD_BRIDGE_DEVICE_ID"],
    "pairing_secret": os.environ["SHOPNOLTD_PAIRING_SECRET"],
    "hostname": os.uname().nodename,
    "platform": "android",
    "agent_version": "2.1",
}).encode()
request = urllib.request.Request(
    gateway + "/api/pairing/consume",
    data=payload,
    headers={"Accept": "application/json", "Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(request, timeout=20) as response:
        pairing = json.loads(response.read().decode("utf-8"))
except Exception as exc:
    raise SystemExit(f"Shopnoltd pairing exchange failed: {exc}") from exc
token = pairing.get("enrollment_token")
if not isinstance(token, str) or len(token) < 10:
    raise SystemExit("Shopnoltd did not return a valid one-time enrollment grant.")
config = {
    "gateway_url": gateway,
    "device_id": os.environ["SHOPNOLTD_BRIDGE_DEVICE_ID"],
    "enrollment_token": token,
}
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as handle:
    json.dump(config, handle)
    handle.write("\n")
PY
unset SHOPNOLTD_PAIRING_SECRET SHOPNOLTD_BRIDGE_DEVICE_ID

echo "Starting the owner-authorized Android ADB diagnostics bridge."
echo "Keep this terminal open. Press Ctrl+C to disconnect the bridge."
python3 "$SCRIPT_DIR/adb_bridge.py"
