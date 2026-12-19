const API_BASE = 'https://api.cloudflare.com/client/v4'
const DEFAULT_TUNNEL_ID = '5d6e037a-7c09-4788-8532-11dba5fc1a72'

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'cache-control': 'no-store, max-age=0',
      'x-content-type-options': 'nosniff',
      'referrer-policy': 'no-referrer',
    },
  })
}

async function sameSecret(provided, expected) {
  if (typeof provided !== 'string' || typeof expected !== 'string' || !provided || !expected) return false
  const encoder = new TextEncoder()
  const [left, right] = await Promise.all([
    crypto.subtle.digest('SHA-256', encoder.encode(provided)),
    crypto.subtle.digest('SHA-256', encoder.encode(expected)),
  ])
  const a = new Uint8Array(left)
  const b = new Uint8Array(right)
  let diff = 0
  for (let i = 0; i < a.length; i += 1) diff |= a[i] ^ b[i]
  return diff === 0
}

async function cfGet(path, token) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: 'GET',
    headers: { authorization: `Bearer ${token}`, accept: 'application/json' },
    signal: AbortSignal.timeout(8000),
  })
  if (!response.ok) throw new Error(`Cloudflare API HTTP ${response.status}`)
  const payload = await response.json()
  if (payload?.success !== true) throw new Error('Cloudflare API returned an unsuccessful response')
  return payload.result
}

async function cfGetAllPages(path, token) {
  const records = []
  let page = 1
  let totalPages = 1
  while (page <= totalPages && page <= 100) {
    const separator = path.includes('?') ? '&' : '?'
    const response = await fetch(`${API_BASE}${path}${separator}per_page=100&page=${page}`, {
      method: 'GET',
      headers: { authorization: `Bearer ${token}`, accept: 'application/json' },
      signal: AbortSignal.timeout(8000),
    })
    if (!response.ok) throw new Error(`Cloudflare API HTTP ${response.status}`)
    const payload = await response.json()
    if (payload?.success !== true || !Array.isArray(payload.result)) {
      throw new Error('Cloudflare DNS API returned an unsuccessful response')
    }
    records.push(...payload.result)
    const reportedPages = Number(payload.result_info?.total_pages || 1)
    totalPages = Number.isFinite(reportedPages) && reportedPages > 0 ? reportedPages : 1
    page += 1
  }
  if (page <= totalPages) throw new Error('Cloudflare DNS record pagination exceeded the 100-page safety limit')
  return records
}

function summarizeDns(records) {
  const expected = [
    'shopnoltd.dpdns.org',
    'api.shopnoltd.dpdns.org',
    'devices.shopnoltd.dpdns.org',
    'auth.shopnoltd.dpdns.org',
    'remote.shopnoltd.dpdns.org',
  ]
  return expected.map((name) => {
    const matches = records.filter((record) => record.name === name)
    return {
      name,
      present: matches.length > 0,
      records: matches.length,
      proxied: matches.length ? matches.every((record) => record.proxied === true) : null,
      types: [...new Set(matches.map((record) => record.type))],
    }
  })
}

export async function onRequest({ request, env }) {
  if (request.method !== 'GET') return json({ error: 'method_not_allowed' }, 405)
  // A missing endpoint credential is a deployment/configuration fault, not an auth failure.
  // Return a generic response so unauthenticated callers learn no configuration names.
  if (!env.SHOPNOLTD_CF_STATUS_TOKEN) return json({ error: 'status_not_configured' }, 503)

  const supplied = request.headers.get('authorization')?.replace(/^Bearer\s+/i, '') || ''
  if (!await sameSecret(supplied, env.SHOPNOLTD_CF_STATUS_TOKEN)) {
    return json({ error: 'unauthorized' }, 401)
  }

  const required = ['CLOUDFLARE_API_TOKEN', 'CLOUDFLARE_ZONE_ID', 'CLOUDFLARE_ACCOUNT_ID']
  const missing = required.filter((key) => !env[key])
  if (missing.length) {
    return json({ error: 'status_not_configured', missing }, 503)
  }

  const token = env.CLOUDFLARE_API_TOKEN
  const account = encodeURIComponent(env.CLOUDFLARE_ACCOUNT_ID)
  const zone = encodeURIComponent(env.CLOUDFLARE_ZONE_ID)
  const tunnel = encodeURIComponent(env.CLOUDFLARE_TUNNEL_ID || DEFAULT_TUNNEL_ID)

  const checks = await Promise.allSettled([
    cfGetAllPages(`/zones/${zone}/dns_records`, token),
    cfGet(`/accounts/${account}/cfd_tunnel/${tunnel}`, token),
    cfGet(`/accounts/${account}/cfd_tunnel/${tunnel}/connections`, token),
    cfGet(`/accounts/${account}/cfd_tunnel/${tunnel}/configurations`, token),
    cfGet(`/accounts/${account}/pages/projects`, token),
  ])

  const names = ['dns', 'tunnel', 'connections', 'ingress_config', 'pages']
  const result = { generated_at: new Date().toISOString(), read_only: true, checks: {} }
  for (let index = 0; index < names.length; index += 1) {
    const item = checks[index]
    if (item.status === 'rejected') {
      result.checks[names[index]] = { status: 'error', message: item.reason?.message || 'Request failed' }
      continue
    }
    const value = item.value
    if (names[index] === 'dns') {
      result.checks.dns = { status: 'ok', total_records: Array.isArray(value) ? value.length : 0, expected_hosts: summarizeDns(Array.isArray(value) ? value : []) }
    } else if (names[index] === 'tunnel') {
      result.checks.tunnel = { status: 'ok', name: value?.name || null, status_detail: value?.status || null, deleted_at: value?.deleted_at || null }
    } else if (names[index] === 'connections') {
      const connections = (Array.isArray(value) ? value : []).flatMap((connector) => Array.isArray(connector.conns) ? connector.conns : [])
      const active = connections.filter((connection) => connection.is_pending_reconnect !== true)
      result.checks.connections = { status: 'ok', connectors: Array.isArray(value) ? value.length : 0, active_connections: active.length, locations: [...new Set(active.map((item) => item.colo_name).filter(Boolean))] }
    } else if (names[index] === 'ingress_config') {
      const ingress = value?.config?.ingress || []
      result.checks.ingress_config = { status: 'ok', ingress_rules: ingress.length, hostnames: [...new Set(ingress.map((item) => item.hostname).filter(Boolean))] }
    } else {
      result.checks.pages = { status: 'ok', projects: (Array.isArray(value) ? value : []).map((project) => ({ name: project.name, production_branch: project.production_branch || null, domains_count: Array.isArray(project.domains) ? project.domains.length : 0 })) }
    }
  }
  result.overall = Object.values(result.checks).every((item) => item.status === 'ok') ? 'ok' : 'partial'
  return json(result)
}
