# Global compatibility baseline

This is the central country, language, IP/network, OS/device, browser and profile contract for Shopnoltd.

- Country and territory choices use the complete ISO 3166-1 alpha-2 set (249 entries).
- Language choices use ISO 639-1 (184 entries), with valid BCP-47 script/region tags allowed for regional variants.
- Country/IP geolocation is advisory. No country or IP is blocked by default; apply specific legal/payment restrictions at the relevant product or transaction boundary.
- IPv4 and IPv6 are supported as network address families. Forwarded client-IP headers are trusted only from configured ingress/load-balancer proxy CIDRs.
- Browser and user-agent detection is advisory. It must not establish identity, authorize actions, or claim compatibility before real testing.
- Device OS/platform capability truth comes from `platform-support.json`; do not upgrade candidate/experimental entries to verified without release-gate evidence.
- A language appearing in the selector catalog does not mean every page has been translated. Track translation coverage separately.

Run the contract checks:

```sh
python -m unittest platform/remote-device/test_global_compatibility.py
```
