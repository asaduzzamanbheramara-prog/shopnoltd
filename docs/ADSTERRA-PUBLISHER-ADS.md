# Adsterra Publisher Ads

## Current integration

The public Shopnoltd homepage has these Adsterra placements wired in:

- Display banners: 300x250, 320x50, 468x60, 728x90, 160x300 and 160x600.
- Native banner.
- Social Bar global format.
- Smartlink, shown as an explicitly labelled user-click sponsored link.
- Publisher referral promotion (a referral link, not a monetized ad unit).

All monetized placements require both the visitor's advertising consent and
the exact-host/exact-placement policy returned by the public advertising
configuration API. The policy is enabled per approved hostname; a provider
must also be approved for that hostname in its publisher dashboard.

The standard display snippets share the global `window.atOptions` variable.
`src/components/AdsterraAds.jsx` serializes their script loading, defers
below-the-fold banners until they approach the viewport, and releases a
stalled queue item after a timeout so one third-party request cannot block
later placements.

## Formats deliberately disabled

**Popunder is disabled.** Do not add Popunder or any automatic redirect format
while Google AdSense is enabled unless a documented publisher-policy review
confirms the combination is allowed. The current global Adsterra format is
the non-popunder Social Bar only.

ProfitOn is a separately controlled, explicitly labelled user-click
sponsored link. Its Shuffle Box and Pop formats remain disabled. Monetag
remains disabled pending its own publisher approval and host/content review.

## Publisher-provided hosts and keys

The supplied code uses the publisher-provided `bicea.org` and `arwf.org`
script/link hosts. Confirm in the official Adsterra dashboard that every key,
zone, and destination belongs to the active Shopnoltd publisher account.
Do not substitute hosts or keys without publisher confirmation.

## Release verification

1. Confirm the website and each zone are approved and active in Adsterra.
2. Confirm all keys and URLs match the publisher dashboard.
3. Run the web portal production build and public-route prerender.
4. Check desktop and mobile layouts, including responsive banner selection.
5. With consent granted in a controlled test browser, verify expected requests
   and check the browser console; also verify no ad scripts load after Reject.
6. Verify the exact hostname and placement policy through the public config API.
7. Confirm impressions and revenue in Adsterra reporting after legitimate
   traffic.

An active policy, script request, or rendered placement does not guarantee an
ad impression or revenue. Never click your own ads or generate artificial
traffic to test earnings.
