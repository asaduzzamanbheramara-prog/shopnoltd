# Microsoft Edge Add-ons listing draft

> Draft only. Verify all statements against the final packaged build and the published privacy policy before submission.

## Name

Shopnoltd Browser Session Connector

## Short description

Connects a browser profile to Shopnoltd Devices and reports authenticated session presence. Does not access tabs or page content.

## Full description

Shopnoltd Browser Session Connector links a Microsoft Edge browser profile to a Browser Profile device registered in your Shopnoltd account. After you enter the device ID and a one-time pairing code from the Shopnoltd Devices dashboard, the extension stores a short-lived session credential in the browser profile and sends periodic presence heartbeats to Shopnoltd.

The extension is designed for presence reporting only. It does not read website content, inspect open tabs, capture screenshots, click page controls, or automate websites. You can disconnect the browser profile from the extension popup. For server-side revocation, use the Shopnoltd Devices dashboard.

## Permissions explanation

- Storage: remembers the paired device identifier and session credential in the browser profile.
- Alarms: schedules periodic session-presence heartbeats.
- Shopnoltd Devices host access: sends pairing and heartbeat requests only to the Shopnoltd Devices service.

## Privacy and data-use notes

The extension processes the device identifier, one-time pairing code during pairing, and a session token returned by the Shopnoltd service. The token is stored locally and sent to the Shopnoltd Devices API for heartbeat authentication. Privacy notice draft: `https://shopnoltd.dpdns.org/browser-session-connector-privacy.html`. Verify that the production URL is live and review the store's data-use declarations before submission.
