// One browser-facing API origin for every Shopnoltd portal module.
import { normalizeApiOrigin } from '../../scripts/api-origin.mjs'

export const API_ORIGIN = normalizeApiOrigin(import.meta.env.VITE_API_BASE, { required: false })

export function requireApiOrigin() {
  if (!API_ORIGIN) {
    throw new Error('Shopnoltd unified API is not configured for this deployment.')
  }
  return API_ORIGIN
}

export function requireApiV1Base() {
  return `${requireApiOrigin()}/api/v1`
}
