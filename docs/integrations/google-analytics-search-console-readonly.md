# Google Analytics 4 and Search Console — read-only connection

Shopnoltd supports connecting Google Analytics 4 (GA4) properties and Google Search Console sites through the existing Google OAuth connection flow.

## Scope and safety

- GA4 requests only `https://www.googleapis.com/auth/analytics.readonly`.
- Search Console requests only `https://www.googleapis.com/auth/webmasters.readonly`.
- The integration discovers properties/sites that the consenting Google account already has permission to access.
- It does not create, add, remove, edit, or submit anything in either Google product.
- Tokens are encrypted by the existing omnichannel OAuth storage and are scoped to the authenticated Shopnoltd user and tenant.
- No Google password, client secret, access token, or refresh token is exposed to the browser or committed to Git.
- The integrations are not used for artificial traffic, automated visits, impressions, clicks, or ranking manipulation.

## Required Google Cloud setup

The existing server-side Google OAuth app credentials must be configured in the social-service runtime secret:

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`

Enable these APIs in the Google Cloud project that owns that OAuth client:

- Google Analytics Admin API (for listing accessible GA4 properties).
- Google Search Console API (for listing verified/accessible sites).

Register the existing callback URI with the Google OAuth client:

`https://shopnoltd.dpdns.org/connections/oauth/callback`

Google may require OAuth consent-screen configuration or verification for the requested scopes. Use a test user while the app is in testing; do not widen the scopes to write access.

## User connection flow

1. Sign in to Shopnoltd.
2. Open Dashboard → Platform Accounts (`/connections/platform-accounts`).
3. Choose **Connect ga4** or **Connect search-console**.
4. Complete Google's hosted account selection and consent screen.
5. Select the exact GA4 property or Search Console site returned by Google.
6. The connection is saved under the current Shopnoltd account and tenant.

For the current Shopnoltd property, the GA4 property ID shown in the user's Analytics URL is `561010886`; the Search Console domain property is `sc-domain:shopnoltd.dpdns.org`. The OAuth account must actually have access to those resources; the IDs alone do not grant access.

## Reporting phase

This change adds secure OAuth authorization and property/site discovery only. It does not yet expose GA4 Data API or Search Console Search Analytics report endpoints in the Shopnoltd dashboard. Those should be added as a separate read-only reporting layer that:
- verifies connection ownership on every request;
- refreshes access tokens server-side and never returns them;
- limits date ranges, dimensions, rows and query complexity;
- labels GA4 first-party events separately from third-party GA4 referral attribution;
- distinguishes sessions, users, page views, key events and Search Console clicks/impressions;
- never labels a visitor as human/verified based only on GA4 or IP-derived geography.

## API references

- Google Analytics Admin API `accountSummaries.list`: https://developers.google.com/analytics/devguides/config/admin/v1/rest/v1beta/accountSummaries/list
- Search Console Sites API `sites.list`: https://developers.google.com/webmaster-tools/v1/sites/list
- Search Console API authorization: https://developers.google.com/webmaster-tools/v1/how-tos/authorizing
