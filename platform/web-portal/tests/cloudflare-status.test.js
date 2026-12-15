import test from 'node:test'
import assert from 'node:assert/strict'
import { onRequest } from '../functions/api/cloudflare/status.js'

const env = {
  SHOPNOLTD_CF_STATUS_TOKEN: 'test-access-token',
  CLOUDFLARE_API_TOKEN: 'test-cloudflare-token',
  CLOUDFLARE_ZONE_ID: 'zone-id',
  CLOUDFLARE_ACCOUNT_ID: 'account-id',
  CLOUDFLARE_TUNNEL_ID: 'tunnel-id',
}

test('Cloudflare status endpoint rejects requests without its separate access token', async () => {
  const response = await onRequest({ request: new Request('https://example.test/api/cloudflare/status'), env })
  assert.equal(response.status, 401)
  assert.deepEqual(await response.json(), { error: 'unauthorized' })
})

test('Cloudflare status endpoint is GET-only', async () => {
  const response = await onRequest({
    request: new Request('https://example.test/api/cloudflare/status', { method: 'POST' }),
    env,
  })
  assert.equal(response.status, 405)
})

test('Cloudflare status endpoint reports a missing access secret as a generic configuration error', async () => {
  const response = await onRequest({
    request: new Request('https://example.test/api/cloudflare/status'),
    env: { ...env, SHOPNOLTD_CF_STATUS_TOKEN: '' },
  })
  assert.equal(response.status, 503)
  assert.deepEqual(await response.json(), { error: 'status_not_configured' })
})

test('Cloudflare status endpoint reports missing server-side configuration without calling Cloudflare', async () => {
  const response = await onRequest({
    request: new Request('https://example.test/api/cloudflare/status', {
      headers: { authorization: 'Bearer test-access-token' },
    }),
    env: { ...env, CLOUDFLARE_ZONE_ID: '' },
  })
  assert.equal(response.status, 503)
  assert.deepEqual(await response.json(), { error: 'status_not_configured', missing: ['CLOUDFLARE_ZONE_ID'] })
})

test('Cloudflare status endpoint makes read-only requests and returns summarized metadata', async () => {
  const originalFetch = globalThis.fetch
  const calls = []
  const payloads = [
    [{ name: 'shopnoltd.dpdns.org', type: 'CNAME', proxied: true, content: 'origin.internal' }],
    { name: 'shopnoltd-tunnel', status: 'healthy', deleted_at: null },
    [{ conns: [{ colo_name: 'IAD', is_pending_reconnect: false }, { colo_name: 'DFW', is_pending_reconnect: true }] }],
    { config: { ingress: [{ hostname: 'shopnoltd.dpdns.org', service: 'http://private-origin:8080' }] } },
    [{ name: 'shopnoltd-web-portal', production_branch: 'main', domains: ['shopnoltd.dpdns.org'] }],
  ]
  globalThis.fetch = async (url, options) => {
    calls.push({ url: String(url), method: options.method, authorization: options.headers.authorization })
    const payload = payloads[calls.length - 1]
    return new Response(JSON.stringify({ success: true, result: payload }), {
      status: 200,
      headers: { 'content-type': 'application/json' },
    })
  }
  try {
    const response = await onRequest({
      request: new Request('https://example.test/api/cloudflare/status', {
        headers: { authorization: 'Bearer test-access-token' },
      }),
      env,
    })
    const body = await response.json()
    assert.equal(response.status, 200)
    assert.equal(body.read_only, true)
    assert.equal(body.overall, 'ok')
    assert.equal(calls.length, 5)
    assert.ok(calls.every((call) => call.method === 'GET'))
    assert.ok(calls.every((call) => call.authorization === 'Bearer test-cloudflare-token'))
    assert.equal(JSON.stringify(body).includes('origin.internal'), false)
    assert.equal(JSON.stringify(body).includes('private-origin'), false)
    assert.equal(body.checks.connections.active_connections, 1)
    assert.deepEqual(body.checks.connections.locations, ['IAD'])
  } finally {
    globalThis.fetch = originalFetch
  }
})


test('Cloudflare status endpoint paginates DNS records before summarizing expected hosts', async () => {
  const originalFetch = globalThis.fetch
  const calls = []
  const firstPage = Array.from({ length: 100 }, (_, index) => ({
    name: `unrelated-${index}.example.test`, type: 'A', proxied: false,
  }))
  const payloads = [
    { result: firstPage, result_info: { page: 1, per_page: 100, total_pages: 2 } },
    { result: [{ name: 'remote.shopnoltd.dpdns.org', type: 'CNAME', proxied: true }], result_info: { page: 2, per_page: 100, total_pages: 2 } },
    { result: { name: 'shopnoltd-tunnel', status: 'healthy', deleted_at: null } },
    { result: [] },
    { result: { config: { ingress: [] } } },
    { result: [] },
  ]
  globalThis.fetch = async (url, options) => {
    calls.push({ url: String(url), method: options.method })
    const isDns = String(url).includes('/dns_records')
    const payload = isDns
      ? payloads[String(url).includes('page=2') ? 1 : 0]
      : payloads[2 + calls.filter(call => !call.url.includes('/dns_records')).length - 1]
    return new Response(JSON.stringify({ success: true, ...payload }), {
      status: 200,
      headers: { 'content-type': 'application/json' },
    })
  }
  try {
    const response = await onRequest({
      request: new Request('https://example.test/api/cloudflare/status', {
        headers: { authorization: 'Bearer test-access-token' },
      }),
      env,
    })
    const body = await response.json()
    assert.equal(response.status, 200)
    assert.equal(body.checks.dns.total_records, 101)
    assert.equal(body.checks.dns.expected_hosts.find(host => host.name === 'remote.shopnoltd.dpdns.org').present, true)
    assert.equal(calls.filter(call => call.url.includes('/dns_records')).length, 2)
    assert.ok(calls.every(call => call.method === 'GET'))
  } finally {
    globalThis.fetch = originalFetch
  }
})
