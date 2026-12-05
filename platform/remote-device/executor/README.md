# Shopnoltd Device Executor

Outbound-only Shopnoltd host executor for supported Windows/Linux/macOS desktop hosts and an experimental Termux-based Android lightweight agent.

The executor does not expose an inbound network listener. It polls the Shopnoltd Remote Device Gateway over HTTPS and executes only explicitly allowlisted operations.

## Device profile reporting

Every enrollment/heartbeat can report a single unified profile containing:

- hostname and operating-system profile
- platform/family information
- local interface IP addresses
- observed public/egress IP address
- detected VPN interface/IP addresses when the VPN is visible to the host
- detected VPN provider/interface name when identifiable
- agent version and last-seen timestamp

The browser device console displays the public IP, local IPs and VPN IPs together for each authorized device. IP values are sanitized as valid IP addresses by the registry before storage/display.

A VPN IP is only reported when the VPN interface is visible to the host. A public IP is the observed HTTPS egress address; it may therefore be the VPN exit IP when traffic is routed through a VPN.

## Automatic first enrollment and reconnect

On first start, the executor submits its one-time enrollment token, validates the
response, writes the returned `agent_id` and HMAC secret to its configuration
file, removes the one-time token, and continues directly into the heartbeat/job
poll loop. It no longer exits after a successful first enrollment.

Before consuming the one-time token, the executor restricts the configuration
directory. On Windows it grants access only to LocalSystem and the local
Administrators group; on POSIX systems it uses directory mode `0700` and file
mode `0600`. The credential file is replaced atomically. If secure persistence
fails after the server consumes the token, revoke/reissue the enrollment token
before retrying because the server returns the HMAC secret only once.

The executor loop continues to send heartbeats and retry transient network failures. The Windows installer registers a per-user logon task; the WSL installer registers a systemd service. Termux can restart the lightweight Android agent after reboot when the optional Termux:Boot add-on is installed and Android permits background activity.

## Installers and Android scope

- Windows: run `install-windows.ps1` from an elevated PowerShell session. It downloads the agent, requests the one-time token through a hidden prompt, restricts the credential file with Windows ACLs, and registers a per-user logon task.
- WSL: use `install-wsl.sh` when WSL systemd is enabled and the agent source is beside the installer.
- macOS: use `install-macos.sh` on the target Mac. It installs a per-user LaunchAgent (no sudo), stores credentials with owner-only permissions, and uses a hidden one-time pairing prompt. A physical Mac test is required before production verification.
- Android: `install-termux.sh` is an experimental lightweight Termux path. It installs Python, requests the one-time token through a hidden prompt, stores credentials with owner-only permissions, and starts a low-frequency heartbeat/job poll. Install Termux:Boot separately if restart-after-reboot is needed, and exempt Termux from Android battery optimization.
- Android Termux support is inventory/heartbeat/approved diagnostics only. It does not provide screen capture, remote input, accessibility control, or a native Android foreground service.
- Remote desktop screen sessions remain a separate MeshCentral capability and require the platform-specific MeshCentral agent and explicit user authorization.

The Windows bootstrapper also checks for a usable Python 3 runtime. If none is
available, it downloads the official Python 3.15.2 x64 embeddable ZIP, verifies
its pinned SHA-256 and the extracted `python.exe` Authenticode signer, and
extracts the portable runtime under
`%ProgramData%\\Shopnoltd\\Python315` without changing the system PATH,
installing pip, or running a system-wide installer. The archive is about 13 MB.
This bootstrap path currently targets Windows x64.

## Website-first and guided Auto Connect

The signed-in Shopnoltd Devices website creates an owner-authorized, device-bound,
single-use pairing session with a short expiry. Windows receives a per-session
downloaded setup file; its pairing grant is not displayed in the page, placed in
a URL, or passed as a process command-line argument. The user approves the
normal Windows UAC prompt. The bootstrapper downloads the reviewed installer
from an immutable Git revision, verifies its SHA-256 digest, and consumes the
grant directly over HTTPS. No browser-to-loopback request, local HTTP listener,
CORS exception, or browser Local Network Access permission is used.

Linux/WSL, macOS and Android/Termux use guided terminal installers with a hidden
one-time pairing prompt; these are not zero-command native one-click flows.
Linux/WSL requires systemd. macOS uses a per-user LaunchAgent and does not need
sudo. Android Termux is diagnostics/heartbeat only. iOS background agents and
browser-native agents are unsupported and must not create pairing sessions.
Do not describe these platform flows as universal one-click Auto Connect.

Pairing secrets are stored by hash in the registry and expire after 10 minutes.
Long-lived executor credentials are persisted with restrictive platform-specific
permissions. Device screen access remains a separate, explicitly authorized
MeshCentral capability.
## Security

- no network-accessible inbound listener; the Windows first-run bridge is temporary and loopback-only on 127.0.0.1
- no arbitrary shell command execution
- fixed read-only operation allowlist
- one job at a time
- bounded execution time
- HTTPS gateway communication
- HMAC authenticated requests
- timestamp + nonce replay protection
- one-time enrollment token

## Initial operations

- system.info
- windows.info
- wsl.info
- k3s.info
- k8s.pods
- k8s.services
- git.status
- shopnoltd.health
- disk.status
- memory.status
- remote-device.status


## Windows-hosted Android ADB bridge (experimental, diagnostics only)

The ADB bridge runs on a trusted Windows/Linux host that already has an Android device paired and authorized with ADB. It reuses the executor HMAC enrollment and heartbeat protocol but reports the attached target as Android. It exposes only fixed, read-only operations: android.info, android.battery, android.network and android.storage. It does not accept shell commands from Shopnoltd.

On the trusted host, install the existing executor Python requirements, then set:
- SHOPNOLTD_EXECUTOR_CONFIG to a private config path for this bridge;
- SHOPNOLTD_ADB_PATH to the official Android Platform Tools adb executable;
- SHOPNOLTD_ADB_SERIAL to the exact paired ADB serial shown by adb devices -l.

Confirm that adb -s SERIAL get-state returns device before starting the bridge. Create an Android device profile in the Shopnoltd Devices page, choose Pair via trusted PC (ADB), and run the copied setup command in WSL. The installer prompts for the device ID, exact ADB serial and pairing code (hidden input), exchanges the code for a one-time enrollment grant, writes a mode-0600 config, and starts adb_bridge.py. The bridge checks the authorized ADB transport before consuming the one-time token and stores the returned agent credential using the existing restricted-permission config writer.

This adapter does not provide screen streaming, touch input, interactive shell, or file transfer. Those require a separate device-visible consent flow and additional review. Keep the bridge host trusted and do not expose its ADB port to the public internet.


### Shopnoltd website pairing for the PC-hosted Android ADB bridge

From the signed-in Devices page, register an Android profile for the Realme phone, then choose **Pair via trusted PC (ADB)** on that profile. Run the copied setup command in WSL on the trusted PC. The installer asks for the device ID, exact ADB serial, ADB binary path and the one-time pairing code (hidden input). It first runs `adb -s SERIAL get-state` and refuses to consume the pairing code unless the result is exactly `device`. It then exchanges the pairing code at `/api/pairing/consume`, writes the returned enrollment grant to a new mode-0600 config, and starts the diagnostics bridge. The pairing code expires after 10 minutes and is single-use.

The website action is distinct from the Android/Termux installer: this ADB adapter runs on the trusted PC and reports the attached phone as Android. It is diagnostics-only and does not provide screen streaming, touch input, interactive shell or file transfer.
