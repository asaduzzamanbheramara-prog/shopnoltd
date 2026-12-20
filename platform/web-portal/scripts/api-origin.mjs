export const LEGACY_API_HOSTS = new Set(['shopnoltd.onrender.com']);

export function normalizeApiOrigin(value, { required = true } = {}) {
  const raw = String(value || '').trim();
  if (!raw) {
    if (required) throw new Error('VITE_API_BASE must point to the verified Unified Customer API.');
    return '';
  }
  let parsed;
  try { parsed = new URL(raw); } catch {
    throw new Error('VITE_API_BASE must be a valid absolute HTTPS URL.');
  }
  if (parsed.protocol !== 'https:') throw new Error('VITE_API_BASE must use HTTPS.');
  if (LEGACY_API_HOSTS.has(parsed.hostname.toLowerCase())) {
    throw new Error('VITE_API_BASE must not point to the legacy Payment Platform v5 service.');
  }
  if (parsed.username || parsed.password || parsed.search || parsed.hash) {
    throw new Error('VITE_API_BASE must not contain credentials, query parameters, or a fragment.');
  }
  let path = parsed.pathname;
  while (path.endsWith('/') && path.length > 1) path = path.slice(0, -1);
  if (path.toLowerCase().endsWith('/api/v1')) path = path.slice(0, -7);
  if (path && path !== '/') throw new Error('VITE_API_BASE must be an API origin, optionally ending in /api/v1.');
  return parsed.origin;
}
