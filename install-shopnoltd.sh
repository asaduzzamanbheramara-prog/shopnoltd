#!/usr/bin/env bash
set -euo pipefail
TAG="shopnoltd-desktop-latest"
REPO="asaduzzamanbheramara-prog/shopnoltd"
API="https://api.github.com/repos/$REPO/releases/tags/$TAG"
BASE_TMP="$(printenv TMPDIR || printf /tmp)"
TMP_DIR="$(mktemp -d "$BASE_TMP/shopnoltd-setup.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT
command -v python3 >/dev/null 2>&1 || { echo "Python 3 is required." >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "curl is required." >&2; exit 1; }
python3 - "$API" "$TMP_DIR/release.json" "$TMP_DIR/prerelease" <<'PY'
import json,sys,urllib.request
req=urllib.request.Request(sys.argv[1],headers={"Accept":"application/vnd.github+json","User-Agent":"Shopnoltd-Setup"})
with urllib.request.urlopen(req,timeout=30) as r: release=json.load(r)
if release.get("tag_name")!="shopnoltd-desktop-latest" or release.get("draft"): raise SystemExit("Official desktop release unavailable.")
with open(sys.argv[2],"w",encoding="utf-8") as f: json.dump(release,f)
with open(sys.argv[3],"w",encoding="utf-8") as f: f.write("yes" if release.get("prerelease") else "no")
PY
if [[ "$(cat "$TMP_DIR/prerelease")" == "yes" ]]; then
  echo "WARNING: the current Shopnoltd desktop build is marked as a PRE-RELEASE."
  if [[ "${SHOPNOLTD_ALLOW_PRERELEASE:-}" == "1" ]]; then
    echo "Pre-release installation explicitly allowed by SHOPNOLTD_ALLOW_PRERELEASE=1."
  elif [[ -t 0 ]]; then
    read -r -p "Continue installing this pre-release? [y/N] " answer
    [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]] || { echo "Cancelled; no changes made." >&2; exit 3; }
  else
    echo "Refusing non-interactive pre-release install. Review the release and set SHOPNOLTD_ALLOW_PRERELEASE=1 to explicitly opt in." >&2
    exit 3
  fi
fi
OS="$(uname -s)"
case "$OS" in Linux) ASSET="Shopnoltd.AppImage";; Darwin) ASSET="Shopnoltd-macOS-universal.zip";; *) echo "Unsupported OS: $OS" >&2; exit 2;; esac
python3 - "$TMP_DIR/release.json" "$ASSET" "$TMP_DIR/asset-url" "$TMP_DIR/checksum-url" <<'PY'
import json,sys
release=json.load(open(sys.argv[1],encoding="utf-8"))
assets={a["name"]:a["browser_download_url"] for a in release.get("assets",[])}
for name,path in ((sys.argv[2],sys.argv[3]),("SHA256SUMS.txt",sys.argv[4])):
 if name not in assets: raise SystemExit("Missing release asset: "+name)
 with open(path,"w",encoding="utf-8") as f: f.write(assets[name])
PY
curl --fail --location --silent --show-error "$(cat "$TMP_DIR/asset-url")" -o "$TMP_DIR/$ASSET"
curl --fail --location --silent --show-error "$(cat "$TMP_DIR/checksum-url")" -o "$TMP_DIR/SHA256SUMS.txt"
EXPECTED="$(awk -v name="$ASSET" '{n=$2; sub(/^.*\//,"",n); sub(/^\*/,"",n); if (n == name) {print tolower($1); exit}}' "$TMP_DIR/SHA256SUMS.txt")"
[[ "$EXPECTED" =~ ^[a-f0-9]{64}$ ]] || { echo "Missing valid SHA-256 entry." >&2; exit 1; }
if command -v sha256sum >/dev/null 2>&1; then ACTUAL="$(sha256sum "$TMP_DIR/$ASSET" | awk '{print tolower($1)}')"; else ACTUAL="$(shasum -a 256 "$TMP_DIR/$ASSET" | awk '{print tolower($1)}')"; fi
[[ "$ACTUAL" == "$EXPECTED" ]] || { echo "SHA-256 mismatch; refusing to install." >&2; exit 1; }
echo "Verified official Shopnoltd artifact ($ACTUAL)."
if [[ "$OS" == Linux ]]; then
 APP_DIR="$HOME/.local/opt/shopnoltd"; DESKTOP_DIR="$HOME/.local/share/applications"
 mkdir -p "$APP_DIR" "$DESKTOP_DIR"
 STAGED_APP="$APP_DIR/.Shopnoltd.AppImage.new.$$"
 trap 'rm -rf "$TMP_DIR"; rm -f "${STAGED_APP:-}"' EXIT
 install -m 0755 "$TMP_DIR/$ASSET" "$STAGED_APP"
 # Stage beside the destination so the final rename is atomic on this filesystem.
 mv -f "$STAGED_APP" "$APP_DIR/Shopnoltd.AppImage"
 cat > "$DESKTOP_DIR/shopnoltd.desktop" <<EOF
[Desktop Entry]
Name=Shopnoltd
Comment=Shopnoltd web portal
Exec=$APP_DIR/Shopnoltd.AppImage
Terminal=false
Type=Application
Categories=Network;
EOF
 chmod 0644 "$DESKTOP_DIR/shopnoltd.desktop"
 echo "Installed/updated for current user: $APP_DIR/Shopnoltd.AppImage"
else
 APP_HOME="$HOME/Applications"; mkdir -p "$APP_HOME"
 ditto -x -k "$TMP_DIR/$ASSET" "$TMP_DIR/unpacked"
 APP_SOURCE="$(find "$TMP_DIR/unpacked" -maxdepth 3 -type d -name '*.app' -print -quit)"
 [[ -n "$APP_SOURCE" ]] || { echo "Verified archive contains no .app bundle." >&2; exit 1; }
 STAGED_APP="$APP_HOME/.Shopnoltd.app.new.$$"
 BACKUP_APP="$APP_HOME/.Shopnoltd.app.backup.$$"
 trap 'rm -rf "$TMP_DIR"; rm -rf "${STAGED_APP:-}"; if [[ -d "${BACKUP_APP:-}" && ! -e "$APP_HOME/Shopnoltd.app" ]]; then mv "$BACKUP_APP" "$APP_HOME/Shopnoltd.app"; fi' EXIT
 # Stage and swap beside the destination. Keep the previous app until the new
 # bundle is in place; restore it automatically if the replacement fails.
 ditto "$APP_SOURCE" "$STAGED_APP"
 if [[ -e "$APP_HOME/Shopnoltd.app" ]]; then mv "$APP_HOME/Shopnoltd.app" "$BACKUP_APP"; fi
 if ! mv "$STAGED_APP" "$APP_HOME/Shopnoltd.app"; then
   if [[ -e "$BACKUP_APP" ]]; then mv "$BACKUP_APP" "$APP_HOME/Shopnoltd.app"; fi
   echo "Could not activate the new app; previous installation was restored." >&2
   exit 1
 fi
 rm -rf "$BACKUP_APP"
 echo "Installed/updated for current user: $APP_HOME/Shopnoltd.app"
fi
echo "Device enrollment remains an explicit owner-authorized step in My Devices."
