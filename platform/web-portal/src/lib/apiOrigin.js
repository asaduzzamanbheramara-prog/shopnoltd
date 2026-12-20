// One browser-facing API origin for every Shopnoltd portal module.
// The value must point at the unified customer API, never the legacy payment service.
const configuredOrigin =
  import.meta.env.VITE_API_BASE ||
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_PLATFORM_API_URL ||
  ''

export const API_ORIGIN = configuredOrigin
  .trim()
  .replace(/\/api\/v1\/?$/i, '')
  .replace(/\/+$/, '')

export function requireApiOrigin() {
  if (!API_ORIGIN) {
    throw new Error('Shopnoltd unified API is not configured for this deployment.')
  }
  return API_ORIGIN
}

export function requireApiV1Base() {
  return `${requireApiOrigin()}/api/v1`
}
