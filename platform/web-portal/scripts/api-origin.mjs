export const LEGACY_API_HOSTS = new Set(['shopnoltd.onrender.com']);
const TUNNEL_SUFFIXES = ['.dpdns.org', '.trycloudflare.com', '.local', '.localhost', '.svc.cluster.local'];

function isNonPublicIp(host) {
  const parts = host.split('.').map(Number);
  if (parts.length === 4 && parts.every((part) => Number.isInteger(part) && part >= 0 && part <= 255)) {
    const [a, b] = parts;
    return a === 0 || a === 10 || a === 127 || (a === 169 && b === 254) ||
      (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) ||
      (a === 100 && b >= 64 && b <= 127);
  }

  // URL.hostname retains brackets around IPv6 literals in some runtimes.
  const ipv6 = host.replace(/^\\[|\\]$/g, '').toLowerCase();
  return ipv6 === '::' || ipv6 === '::1' || ipv6.startsWith('fc') ||
    ipv6.startsWith('fd') || /^fe[89ab]/.test(ipv6) ||
    ipv6.startsWith('::ffff:');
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
  const host = parsed.hostname.toLowerCase().replace(/^\\[|\\]$/g, '');
  if (LEGACY_API_HOSTS.has(host)) {
    throw new Error('VITE_API_BASE must not point to the legacy Payment Platform v5 service.');
  }
  if (TUNNEL_SUFFIXES.some((suffix) => host.endsWith(suffix)) || host === 'localhost' ||
      host === '127.0.0.1' || host === '::1' || host === '0.0.0.0' || isNonPublicIp(host)) {
    throw new Error('VITE_API_BASE must not point to a PC-1 tunnel, local, private, or cluster-internal host.');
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
