# Shopnoltd Setup

The desktop bootstrapper installs or updates the thin Shopnoltd desktop client for the current user. It does not silently enroll a device, grant remote access, install a browser extension, or change cloud infrastructure.

## Windows 10/11

Open PowerShell (no administrator rights are needed for the desktop app installer) and run:

```powershell
$u='https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/main/install-shopnoltd.ps1'
$p=Join-Path $env:TEMP 'install-shopnoltd.ps1'
Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile $p
powershell.exe -NoProfile -ExecutionPolicy Bypass -File $p
```

The script retrieves the official rolling release, verifies the SHA-256 checksum of `Shopnoltd-Setup.exe`, and only then launches the installer. If GitHub marks the release as a pre-release, the script clearly warns and requires an explicit `y` confirmation before downloading or running it. For deliberate non-interactive use, set `$env:SHOPNOLTD_ALLOW_PRERELEASE='1'` in that PowerShell session; this is an explicit opt-in, not the default. Downloads are staged in a unique temporary directory and cleaned up afterward, so concurrent setup runs do not overwrite one another's files. It offers to open My Devices so the owner can separately enroll the host agent.

## Linux

```bash
curl -fsSLo install-shopnoltd.sh https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/main/install-shopnoltd.sh
bash install-shopnoltd.sh
```

The script warns and requires explicit confirmation when the GitHub release is marked as a pre-release, then verifies the official AppImage checksum and installs it under `~/.local/opt/shopnoltd`, with a per-user desktop entry. Non-interactive runs refuse pre-releases unless `SHOPNOLTD_ALLOW_PRERELEASE=1` is explicitly set. No root access is required.

## macOS

```bash
curl -fsSLo install-shopnoltd.sh https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/main/install-shopnoltd.sh
bash install-shopnoltd.sh
```

The script warns and requires explicit confirmation when the GitHub release is marked as a pre-release, then verifies the universal ZIP checksum and installs the app under `~/Applications`. Non-interactive runs refuse pre-releases unless `SHOPNOLTD_ALLOW_PRERELEASE=1` is explicitly set. Apple signing/notarization still depends on the release's signing status; this bootstrapper does not bypass Gatekeeper.

## Important boundaries

- Re-running the bootstrapper installs the latest published desktop build (repair/update by reinstall); this is not a background in-app updater.
- Host-agent enrollment is a separate owner-authorized action in [My Devices](https://shopnoltd.dpdns.org/devices). Pairing codes remain single-use and must not be put in command-line arguments or URLs.
- Browser extensions require the browser's own install and permission flow.
- Cloud/Kubernetes/ArgoCD repair is server-side work and is not performed by a desktop installer.
- iOS, Android native app distribution, TV platforms, and unsupported host architectures are not installed by these desktop scripts.
- Only use the official repository URLs above. The scripts fail closed if release assets or matching SHA-256 entries are missing or invalid.
