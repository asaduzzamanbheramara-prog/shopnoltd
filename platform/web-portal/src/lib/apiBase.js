// One public API origin shared by every browser-facing feature.
// Keep customer traffic on the dedicated Unified API, never the legacy
// Payment Platform service. Build-time variables may override it for staging.
const configured =
  import.meta.env.VITE_API_BASE ||
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_PLATFORM_API_URL ||
  'https://shopnoltd-unified-api-akda.onrender.com'

export const API_BASE = configured.replace(/\/+$/, '').replace(/\/api\/v1$/, '')

if (import.meta.env.PROD) {
  const parsed = new URL(API_BASE)
  const legacyPaymentHost = ['shopnoltd', 'onrender.com'].join('.')
  if (parsed.protocol !== 'https:' || parsed.hostname === legacyPaymentHost) {
    throw new Error('Invalid production API origin: configure the HTTPS Shopnoltd Unified API endpoint.')
  }
}
