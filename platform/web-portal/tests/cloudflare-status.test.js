import test from 'node:test'
import assert from 'node:assert/strict'
import { onRequest } from '../public/functions/api/cloudflare/status.js'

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
