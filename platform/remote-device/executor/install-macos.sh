#!/usr/bin/env bash
set -euo pipefail

DEVICE_ID="${1:-}"
GATEWAY_URL="${2:-https://devices.shopnoltd.dpdns.org}"
AGENT_URL="${3:-https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/main/platform/remote-device/executor/agent.py}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This installer is for macOS only." >&2; exit 2
fi
if [[ -z "$DEVICE_ID" || ! "$DEVICE_ID" =~ ^[A-Za-z0-9_-]{10,100}$ ]]; then
  echo "A valid Shopnoltd device ID is required." >&2; exit 2
fi
if [[ "$GATEWAY_URL" != https://* || "$AGENT_URL" != https://* ]]; then
  echo "Shopnoltd URLs must use HTTPS." >&2; exit 2
fi
command -v python3 >/dev/null 2>&1 || { echo "Install Python 3 first (for example, from python.org)." >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "curl is required." >&2; exit 1; }

BASE="$HOME/Library/Application Support/Shopnoltd/Executor"
CONFIG_DIR="$HOME/.config/shopnoltd"
CONFIG_FILE="$CONFIG_DIR/executor.json"
PLIST="$HOME/Library/LaunchAgents/com.shopnoltd.executor.plist"
mkdir -p "$BASE" "$CONFIG_DIR" "$(dirname "$PLIST")"
chmod 0700 "$BASE" "$CONFIG_DIR"

AGENT_TMP="$BASE/agent.py.tmp"
curl --fail --silent --show-error --location --proto '=https' --tlsv1.2 "$AGENT_URL" -o "$AGENT_TMP"
EXPECTED_AGENT_SHA256="df09189b0de2f404704f0a839521a0406c4317154509f6866aa6411a6287327e"
ACTUAL_AGENT_SHA256="$(shasum -a 256 "$AGENT_TMP" | awk '{print $1}')"
if [[ "$ACTUAL_AGENT_SHA256" != "$EXPECTED_AGENT_SHA256" ]]; then
  rm -f "$AGENT_TMP"
  echo "Downloaded Shopnoltd agent failed its SHA-256 integrity check." >&2
  exit 1
fi
mv "$AGENT_TMP" "$BASE/agent.py"
chmod 0700 "$BASE/agent.py"

python3 - "$CONFIG_FILE" "$DEVICE_ID" "$GATEWAY_URL" <<'PY'
import getpass, json, os, socket, sys, urllib.error, urllib.request
from pathlib import Path
path, device_id, gateway_url = sys.argv[1:]
secret = getpass.getpass("Paste the one-time Shopnoltd pairing code (input hidden): ").strip()
if not (20 <= len(secret) <= 128):
    raise SystemExit("Pairing code is missing or invalid.")
payload = json.dumps({"device_id": device_id, "pairing_secret": secret,
                      "hostname": socket.gethostname(), "platform": "macos",
                      "agent_version": "2.1"}).encode()
request = urllib.request.Request(gateway_url.rstrip("/") + "/api/pairing/consume",
    data=payload, headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"Shopnoltd-Device-Installer/2.1"},
    method="POST")
try:
    with urllib.request.urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))
except urllib.error.HTTPError as exc:
    response_body = exc.read(2048).decode("utf-8", errors="replace")
    try:
        error_payload = json.loads(response_body)
        detail = error_payload.get("detail") if isinstance(error_payload, dict) else None
    except (ValueError, TypeError):
        detail = None
    reason = str(detail or "The pairing service rejected this code.")
    raise SystemExit(f"Pairing rejected (HTTP {exc.code}): {reason}") from None
except urllib.error.URLError as exc:
    raise SystemExit(f"Pairing service could not be reached: {exc.reason}") from None
except Exception as exc:
    raise SystemExit(f"Pairing failed: {type(exc).__name__}") from None
token = result.get("enrollment_token")
if not isinstance(token, str) or len(token) < 10:
    raise SystemExit("Pairing service did not return an enrollment grant.")
target = Path(path)
tmp = target.with_name(target.name + ".tmp")
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump({"gateway_url":gateway_url.rstrip("/"), "device_id":device_id,
                   "enrollment_token":token}, stream)
        stream.write("\n")
    os.chmod(tmp, 0o600); os.replace(tmp, target)
finally:
    try: tmp.unlink()
    except FileNotFoundError: pass
PY
chmod 0600 "$CONFIG_FILE"

cat > "$BASE/run-agent.sh" <<'EOF'
#!/bin/sh
BASE="$HOME/Library/Application Support/Shopnoltd/Executor"
export SHOPNOLTD_EXECUTOR_CONFIG="$HOME/.config/shopnoltd/executor.json"
python3 "$BASE/agent.py"
status=$?
# A rejected/spent enrollment grant is terminal; don't let launchd loop forever.
if [ "$status" -eq 78 ]; then exit 0; fi
exit "$status"
EOF
chmod 0700 "$BASE/run-agent.sh"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.shopnoltd.executor</string>
  <key>ProgramArguments</key><array><string>$BASE/run-agent.sh</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$BASE/agent.log</string>
  <key>StandardErrorPath</key><string>$BASE/agent.log</string>
</dict></plist>
EOF
chmod 0600 "$PLIST"
launchctl bootout "gui/$(id -u)/com.shopnoltd.executor" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl kickstart -k "gui/$(id -u)/com.shopnoltd.executor"

echo "Shopnoltd macOS executor installed for this user and started."
echo "No administrator privileges or inbound network listener are required."
echo "Status: launchctl print gui/$(id -u)/com.shopnoltd.executor"
echo "Logs:   $BASE/agent.log"
echo "This agent provides heartbeat and approved diagnostics, not screen control."
