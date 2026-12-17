# Affiliate provider API setup

## Amazon Associates — Creators API (US)

Shopnoltd now contains a server-side Amazon Creators API connector. It does not expose Amazon credentials to the browser and does not activate affiliate links by itself.

### Eligibility gate

Amazon's current Creators API onboarding documentation says the Associates account must have at least **10 qualifying sales in the trailing 30 days**, be enrolled for the target marketplace, register for Creators API, and generate credentials. The user's Associates dashboard currently shows zero earnings and zero clicks, so API eligibility must be confirmed in Associates Central before expecting live product search to work.

Amazon has deprecated PA-API 5.0; new work must use Creators API.

### Required API-service environment variables

Set these only in the API service's private environment (for example, the Render API service environment), never in the web portal or a committed file:

- `AMAZON_CREATORS_CLIENT_ID` — Creators API client ID
- `AMAZON_CREATORS_CLIENT_SECRET` — Creators API client secret
- `AMAZON_ASSOCIATE_TAG` — the approved US tracking ID (for example, the account's own US tag)
- `AMAZON_CREATORS_MARKETPLACE` — optional; defaults to `www.amazon.com`

Do not copy keys into chat, GitHub source, browser storage, or frontend environment variables.

### Endpoints

Both endpoints require a Shopnoltd bearer token and the `platform_admin` realm role:

- `GET /api/v1/affiliate/providers/amazon/status`
- `GET /api/v1/affiliate/providers/amazon/products?q=wireless%20headphones&item_count=10`

The product endpoint calls Amazon's Creators API SearchItems operation, requests title, primary image and offer price, and returns only Amazon product detail URLs. Access tokens are cached in the API process until shortly before expiry. Upstream error bodies and credentials are never returned to clients.

### Still required before production use

1. Complete the Amazon US tax interview in Associates Central. This is a payout/onboarding requirement and does not itself grant Creators API access.
2. Confirm the account has the current qualifying-sales threshold and request Creators API access.
3. Create credentials in Associates Central and set the four environment variables above.
4. Call the status endpoint, then test a product search as a platform administrator.
5. Review Amazon's current Program Policies and Product Advertising Content license before publishing API-supplied content. Respect its display, refresh, attribution, disclosure and linking rules.

The first implementation is intentionally US-only because the known tracking tag is the US Associates tag. Canada requires its own confirmed marketplace tag and locale-specific verification before enabling it.

## CJ Affiliate and impact.com

The Shopnoltd UI records these providers as not yet API-connected. Their existing account/property approval does not automatically grant API access. A real connector still requires the publisher-side API credentials, documented endpoints/scopes, and account permission. No guessed endpoint, token, or tracking ID is embedded in this code. Once those are available in the provider account, add separate server-side adapters and keep credentials in the API service's private environment.

## Safety

- No provider is auto-enabled by this change.
- No user wallet or commission settlement is affected.
- No live provider account, tax profile, bank detail, or production secret is modified.
- Test/sandbox conversions remain separate from actual network commissions.
