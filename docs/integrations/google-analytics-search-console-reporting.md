# Google Analytics and Search Console reporting API

This reporting layer consumes the read-only Google connections created by the companion OAuth PR. It is intended for the Shopnoltd Admin Dashboard and never creates traffic, visits, impressions, or clicks.

## Endpoints

All routes require a Shopnoltd bearer token. The authenticated user and tenant are taken from the verified token; clients cannot supply a tenant or user ID.

### GA4

`GET /api/v1/omnichannel/oauth/reports/ga4`

Query parameters:
- `start_date`, `end_date`: optional ISO dates; defaults to the last 28 complete days. Maximum 90 days.
- `dimensions`: comma-separated allowlisted GA4 dimensions; default `date`.
- `metrics`: comma-separated allowlisted metrics; default `sessions,activeUsers,newUsers`.
- `limit`: 1–1000; default 100.
- `account_id`: optional exact GA4 property ID when multiple properties are connected.

Supported dimensions: `date`, `country`, `city`, `deviceCategory`, `browser`, `operatingSystem`, `sessionSourceMedium`, `sessionDefaultChannelGroup`, `pageTitle`, `pagePath`, `landingPage`, `eventName`.

Supported metrics: `activeUsers`, `newUsers`, `sessions`, `screenPageViews`, `eventCount`, `engagementRate`, `bounceRate`, `averageSessionDuration`, `conversions`, `totalRevenue`.

### Search Console

`GET /api/v1/omnichannel/oauth/reports/search-console`

Query parameters:
- `start_date`, `end_date`: same 90-day bound and default.
- `dimensions`: up to three allowlisted dimensions; default `date,query`. An empty value requests property totals.
- `search_type`: `web`, `image`, `video`, `news`, `discover`, or `googleNews`; default `web`.
- `limit`: 1–25000; default 1000.
- `account_id`: optional exact Search Console site URL when multiple sites are connected.

Supported dimensions: `date`, `query`, `page`, `country`, `device`, `searchAppearance`. Google returns clicks, impressions, CTR and average position.

## Security and limits

- Tokens are selected only by verified tenant, user, provider and platform; optional `account_id` selects an exact connected property.
- Stored credentials are decrypted server-side and never returned.
- Expiring credentials are refreshed server-side and the encrypted access token/expiry are updated in the existing token table.
- Reporting scopes remain `analytics.readonly` and `webmasters.readonly`.
- Dimensions, metrics, date range and row limits are allowlisted/bounded.
- API failures return a generic message rather than forwarding raw Google responses or tokens.
- The API reports measured analytics; it does not identify a visitor as human, guarantee attribution, or infer that an ad click is genuine.

Google APIs:
- GA4 Data API `properties.runReport`: https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/properties/runReport
- Search Console Search Analytics `query`: https://developers.google.com/webmaster-tools/v1/searchanalytics/query
