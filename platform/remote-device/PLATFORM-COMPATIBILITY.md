# Cloud Device Platform and Version Matrix

This file documents the central compatibility contract in `platform-support.json`.

## Support policy

A version range marked `candidate_requires_validation` is a test target, **not a production support promise**. Change it to `supported_verified` only after CI or physical-device testing covers installation, pairing, authenticated heartbeat, reboot/reconnect, and the listed capabilities. Keep unsupported capabilities explicit.

## Current implementation inventory

| Platform | Current implementation | Honest capability boundary |
|---|---|---|
| Windows | `executor/install-windows.ps1` and website bootstrapper | Outbound executor; screen access is a separate MeshCentral agent |
| Linux / WSL | `executor/install-wsl.sh` | systemd-based path; native distro packages not yet verified |
| macOS | `executor/install-macos.sh` | LaunchAgent path exists; physical Mac validation required |
| Android phone/tablet | `executor/install-termux.sh` | Experimental Termux heartbeat, inventory and approved diagnostics only |
| Android TV / Google TV | No installer | Not implemented |
| Samsung Tizen TV | No installer | Not implemented |
| LG webOS TV | No installer | Not implemented |
| Roku TV | No installer | Not implemented |
| iOS / iPadOS | No native agent | Not implemented |
| Browser | Chromium (Chrome, Edge, Brave, Opera, Vivaldi), Gecko (Firefox), WebKit (Safari) adapter targets | Presence-only candidate; each engine needs its own extension build, permission review, and browser E2E validation; no tab, page, screen, host, or remote-control access today |
| Render | No device agent | Must use a separate Render service integration, never a Windows host installer |

## Installer and enrollment requirements

1. Device creation is authenticated and owner-bound by the gateway. Do not accept an owner ID from browser input.
2. Pairing grants are short-lived, single-use, device- and platform-bound, and consumed over HTTPS.
3. Never place pairing grants in a URL, downloaded static artifact, shell history, process arguments, repository, or logs.
4. Each downloaded installer must use an immutable source revision and a pinned SHA-256 digest.
5. Platform selection must be explicit when browser detection is ambiguous. Browser user-agent data is advisory; the installed agent is authoritative for OS version and architecture.
6. Android setup must be presented as a Termux command and must never return a Windows `.cmd` or `.exe` artifact.
7. TV and iOS categories must not show a fake Auto Connect action until a platform-native implementation exists.
8. Browser and Render profiles are not native host executors. Browser profiles must display a profile-only state; do not offer native Auto Connect, pairing, or MeshCentral controls until a dedicated browser integration exists.

## Required release gates

For each platform/version/architecture combination:

- Compatibility detection returns the expected OS family, version and architecture.
- Installer download returns the correct file type and immutable artifact.
- SHA-256 verification passes.
- Pairing succeeds once; reuse and expired grants are rejected.
- Authenticated heartbeat changes status to online within the documented interval.
- Hostname and OS/system profile are reported.
- Reboot/background restart reconnects where the OS permits it.
- Only the declared capability set is exposed.
- Negative tests confirm unsupported versions and platforms cannot be mislabeled as supported.

## Version lifecycle

- `candidate_requires_validation`: candidate matrix entry; no production support claim.
- `supported_verified`: all release gates passed on a named version and architecture.
- `unsupported`: deliberately blocked or technically incompatible.
- `not_applicable`: no native OS version applies (for example, managed Render runtime).

Update the JSON manifest and its tests in the same pull request whenever a version range or installer changes.
