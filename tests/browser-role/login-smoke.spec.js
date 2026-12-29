import { test, expect } from '@playwright/test'

const baseURL = (process.env.SHOPNOLTD_BASE_URL || 'https://shopnoltd.dpdns.org').replace(/\/$/, '')
const authPattern = 'https://auth.shopnoltd.dpdns.org/**'

test('login uses Shopnoltd-native Keycloak credentials and never hints a social IdP', async ({ page }) => {
  const requests = []
  await page.route(authPattern, async route => {
    requests.push(route.request().url())
    // Capture the OIDC handoff only; never submit credentials in this smoke test.
    await route.abort()
  })

  await page.goto(baseURL + '/login', { waitUntil: 'domcontentloaded' })
  await expect(page.getByRole('heading', { name: 'Sign in to Shopnoltd' })).toBeVisible()
  await expect(page.getByText('Use your Shopnoltd email address and password.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Continue with Shopnoltd', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: /Google|Facebook|GitHub/ })).toHaveCount(0)

  await page.getByRole('button', { name: 'Continue with Shopnoltd', exact: true }).click()
  await expect.poll(() => requests.length, { timeout: 10000 }).toBeGreaterThan(0)

  const url = new URL(requests[0])
  expect(url.origin).toBe('https://auth.shopnoltd.dpdns.org')
  expect(url.pathname).toBe('/realms/shopnoltd/protocol/openid-connect/auth')
  expect(url.searchParams.get('client_id')).toBe('shopnoltd-web')
  expect(url.searchParams.get('redirect_uri')).toBe(baseURL + '/callback')
  expect(url.searchParams.get('response_type')).toBe('code')
  expect(url.searchParams.get('scope')).toContain('openid')
  expect(url.searchParams.get('state') || '').toMatch(/^[A-Za-z0-9_-]{32}$/)
  expect(url.searchParams.get('code_challenge') || '').not.toBe('')
  expect(url.searchParams.get('code_challenge_method')).toBe('S256')
  expect(url.searchParams.get('prompt')).toBe('login')
  expect(url.searchParams.get('kc_idp_hint')).toBeNull()
})
