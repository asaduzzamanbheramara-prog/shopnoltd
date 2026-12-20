export const LEGACY_API_HOSTS = new Set(['shopnoltd.onrender.com']);
const TUNNEL_SUFFIXES = ['.dpdns.org', '.trycloudflare.com', '.local', '.localhost', '.svc.cluster.local'];

function isIpLiteral(host) {
  // URL.hostname keeps IPv6 literals bracketed and canonicalizes IPv4 variants.
  if (host.startsWith('[') && host.endsWith(']')) return true;
  const parts = host.split('.');
  return parts.length === 4 &&
    parts.every((part) => /^[0-9]{1,3}$/.test(part) && Number(part) >= 0 && Number(part) <= 255);
}

function isPublicDnsHostname(host) {
  // Require a fully-qualified DNS hostname. This rejects malformed labels,
  // single-label/internal names, underscores, and numeric shorthand hosts.
  if (!host || host.length > 253 || host.endsWith('.')) return false;
  const labels = host.split('.');
  if (labels.length < 2) return false;
  return labels.every((label) =>
    label.length >= 1 &&
    label.length <= 63 &&
    /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/.test(label)
  );
}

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
  const host = parsed.hostname.toLowerCase();
  if (LEGACY_API_HOSTS.has(host)) {
    throw new Error('VITE_API_BASE must not point to the legacy Payment Platform v5 service.');
  }
  if (isIpLiteral(host) || !isPublicDnsHostname(host) ||
      TUNNEL_SUFFIXES.some((suffix) => host.endsWith(suffix)) ||
      host === 'localhost' || host.endsWith('.localhost')) {
    throw new Error('VITE_API_BASE must use a public DNS hostname, not a PC-1 tunnel, local, private, or cluster-internal host.');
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
