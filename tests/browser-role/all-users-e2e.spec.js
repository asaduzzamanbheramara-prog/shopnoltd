import { test, expect } from '@playwright/test'
import fs from 'node:fs'
import crypto from 'node:crypto'

const app = (process.env.SHOPNOLTD_BASE_URL || 'https://shopnoltd.dpdns.org').replace(/\/$/, '')
const kc = (process.env.KEYCLOAK_BASE_URL || 'https://auth.shopnoltd.dpdns.org').replace(/\/$/, '')
const realm = process.env.KEYCLOAK_REALM || 'shopnoltd'
const adminRole = process.env.ADMIN_ROLE || 'platform_admin'
const authRoutes = (process.env.AUTH_ROUTES || '/dashboard').split(',').map(s => s.trim()).filter(Boolean)
const admin = kc + '/admin/realms/' + realm
const shardIndex = Number(process.env.USER_SHARD_INDEX || 0)
const shardCount = Math.max(1, Number(process.env.USER_SHARD_COUNT || 1))
const perUserTimeoutMs = Math.max(30000, Number(process.env.PER_USER_TIMEOUT_MS || 120000))

function writeReport(rows) {
  fs.mkdirSync('reports', { recursive: true })
  const header = 'user_ref,status,failed_step,detail'
  const csv = [header, ...rows.map(r => [r.user_ref, r.status, r.failed_step, '"' + r.detail.replaceAll('"', "'") + '"'].join(','))]
  fs.writeFileSync(`reports/all-users-e2e-shard-${shardIndex}.csv`, csv.join('\n') + '\n')
}

async function getToken(request) {
  const res = await request.post(`${kc}/realms/${realm}/protocol/openid-connect/token`, {
    form: {
      grant_type: 'client_credentials',
      client_id: process.env.KEYCLOAK_E2E_CLIENT_ID,
      client_secret: process.env.KEYCLOAK_E2E_CLIENT_SECRET,
    },
    timeout: 15000,
  })
  if (!res.ok()) throw new Error(`token HTTP ${res.status()}`)
  return (await res.json()).access_token
}

test('every real user: login via impersonation + read-only functionality checks', async ({ browser, request }) => {
  test.setTimeout(345 * 60 * 1000)
  for (const k of ['KEYCLOAK_E2E_CLIENT_ID', 'KEYCLOAK_E2E_CLIENT_SECRET']) {
    if (!process.env[k]) throw new Error(`Missing ${k}`)
  }

  const token0 = await getToken(request)

  const users = []
  for (let first = 0; ; first += 100) {
    const r = await request.get(`${admin}/users?first=${first}&max=100&briefRepresentation=false`, {
      headers: { Authorization: `Bearer ${token0}` }, timeout: 30000,
    })
    if (!r.ok()) throw new Error(`users HTTP ${r.status()}`)
    const page = await r.json()
    users.push(...page)
    if (page.length < 100) break
  }
  let targets = users.filter(u => !u.username?.startsWith('service-account-') && !u.username?.startsWith('autotest_'))
  if (process.env.LIMIT_USERS) targets = targets.slice(0, Number(process.env.LIMIT_USERS))
  const totalTargets = targets.length
  targets = targets.filter((_, index) => index % shardCount === shardIndex)
  console.log(`Shard ${shardIndex + 1}/${shardCount}: ${targets.length}/${totalTargets} users assigned`)

  const rows = []
  for (const u of targets) {
    const row = {
      user_ref: crypto.createHash('sha256').update(u.id).digest('hex').slice(0, 16),
      status: 'IN_PROGRESS', failed_step: '', detail: '',
    }
    rows.push(row)
    console.log(`Shard ${shardIndex + 1}: starting user ${row.user_ref}`)
    // Persist a checkpoint before starting each account. If the suite hits its
    // global timeout, the artifact still identifies the last account reached.
    writeReport(rows)
    if (!u.enabled) { row.status = 'SKIPPED_DISABLED'; writeReport(rows); continue }

    let step = 'start'
    const ctx = await browser.newContext()
    ctx.setDefaultTimeout(15000)
    ctx.setDefaultNavigationTimeout(20000)
    const page = await ctx.newPage()
    const problems = []
    page.on('pageerror', () => problems.push('uncaught_js_error'))
    page.on('response', r => {
      if (r.url().startsWith(`${app}/api`) && (r.status() >= 500 || r.status() === 401)) problems.push(`api_${r.status()}`)
    })
    let timeoutHandle
    try {
      await Promise.race([
        (async () => {
      const token = await getToken(request)

      const headers = { Authorization: `Bearer ${token}` }
      if ((u.requiredActions || []).length) row.detail = 'has_required_actions'

      step = 'impersonate'
      const imp = await ctx.request.post(`${admin}/users/${u.id}/impersonation`, { headers, timeout: 20000 })
      if (!imp.ok()) throw new Error(`impersonation HTTP ${imp.status()}`)

      step = 'login'
      await page.goto(`${app}/login`, { waitUntil: 'domcontentloaded' })

      // The site-wide privacy dialog blocks pointer events until the visitor makes
      // a choice. Reject optional analytics/advertising in this ephemeral test
      // context, matching the authenticated production smoke test.
      const consentDialog = page.getByRole('dialog', { name: /Privacy & cookie preferences/i })
      if (await consentDialog.isVisible().catch(() => false)) {
        await consentDialog.getByRole('button', { name: /Reject all/i }).click()
        await expect(consentDialog).toBeHidden()
      }

      await page.getByRole('button', { name: 'Continue with Shopnoltd' }).click()

      if ((u.requiredActions || []).includes('UPDATE_PASSWORD') || (u.requiredActions || []).includes('VERIFY_EMAIL')) {
        // Keycloak stops at its own required-action page instead of completing
        // the callback to /dashboard. That's expected, not a site bug: this
        // account cannot finish a real login until the user sets a password
        // (or verifies email), so there is nothing our app can be tested for yet.
        await page.waitForURL(
          url => !new URL(url).hostname.startsWith(new URL(app).hostname) || new URL(url).pathname.includes('/login-actions/'),
          { timeout: 15000 },
        ).catch(() => {})
        row.status = 'NOT_TESTABLE'
        row.failed_step = ''
        row.detail = 'blocked_by_required_action:' + (u.requiredActions || []).join('|')
        writeReport(rows)
        return
      }

      await page.waitForURL(url => new URL(url).pathname === '/dashboard', { timeout: 30000 })
      await expect.poll(
        () => page.evaluate(() => Boolean(localStorage.getItem('shopno_token'))),
        { timeout: 10000 },
      ).toBe(true)

      step = 'role-access'
      const rr = await request.get(`${admin}/users/${u.id}/role-mappings/realm/composite`, { headers, timeout: 15000 })
      const roles = rr.ok() ? (await rr.json()).map(x => x.name) : []
      await page.goto(`${app}/admin`, { waitUntil: 'domcontentloaded', timeout: 20000 })
      // The document can reach DOMContentLoaded before the React SPA mounts.
      // Wait for the root app to render before evaluating its client-side route guard.
      await expect(page.locator('#root')).not.toBeEmpty()
      // React Router's AdminRoute redirects after the SPA hydrates. Do not
      // classify the initial document URL as authorization success/failure;
      // wait for the client-side guard to settle before checking access.
      if (!roles.includes(adminRole)) {
        await page.waitForURL(url => url.pathname === '/dashboard', { timeout: 15000 })
      } else {
        await page.waitForURL(url => url.pathname === '/admin' || url.pathname.startsWith('/admin/'), { timeout: 15000 })
      }
      const onAdmin = new URL(page.url()).pathname.startsWith('/admin')
      if (roles.includes(adminRole) && !onAdmin) throw new Error('admin role but /admin not accessible')
      if (!roles.includes(adminRole) && onAdmin) throw new Error('non-admin can open /admin')

      step = 'routes'
      for (const route of authRoutes) {
        const res = await page.goto(`${app}${route}`, { waitUntil: 'domcontentloaded', timeout: 20000 })
        if (!res || res.status() >= 400) throw new Error(`${route} HTTP ${res?.status()}`)
        if (new URL(page.url()).pathname.startsWith('/login')) throw new Error(`${route} bounced to /login`)
      }

      step = 'logout'

      await page.goto(`${app}/dashboard`, { waitUntil: 'domcontentloaded', timeout: 20000 })
      const out = page.getByRole('button', { name: /log ?out|sign ?out/i })
        .or(page.getByRole('link', { name: /log ?out|sign ?out/i })).first()
      if (await out.count()) {
        await out.click()
        await expect.poll(
          () => page.evaluate(() => Boolean(localStorage.getItem('shopno_token'))),
          { timeout: 10000 },
        ).toBe(false)
      } else {
        row.detail = (row.detail ? row.detail + ';' : '') + 'logout_control_not_found'
      }

      step = 'errors'
      if (problems.length) throw new Error([...new Set(problems)].join(','))
        })(),
        new Promise((_, reject) => {
          timeoutHandle = setTimeout(() => reject(new Error(`user_timeout_${perUserTimeoutMs}ms`)), perUserTimeoutMs)
        }),
      ])
      if (row.status === 'IN_PROGRESS') row.status = 'PASS'
    } catch (e) {
      const message = String(e.message)
      row.status = message.startsWith('user_timeout_') ? 'TIMEOUT' : 'FAIL'
      row.failed_step = message.startsWith('user_timeout_') ? 'user-timeout' : step

      // Record only allowlisted, non-sensitive login diagnostics. Never capture
      // full page text, query strings, tokens, usernames, email addresses or codes.
      let location = 'location_unavailable'
      try {
        const current = new URL(page.url())
        location = `${current.hostname}${current.pathname}`
      } catch {}
      const authMessage = await page.locator('body').innerText().catch(() => '')
      const safeAuthMessage = authMessage.split('\n')
        .map(line => line.trim())
        .find(line => /invalid username|invalid password|account disabled|account is disabled|invalid authenticator|invalid one-time|verify your email|temporarily disabled|too many attempts|update password|verify email/i.test(line))
        ?.replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[EMAIL]')
        ?.slice(0, 100)
      const safeError = message.split('\n')[0]
        .replace(/Bearer\s+\S+/gi, 'Bearer [REDACTED]')
        .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[EMAIL]')
        .replace(/https?:\/\/[^\s)]+/gi, '[URL]')
        .slice(0, 120)
      row.detail = `${safeError}; location=${location}${safeAuthMessage ? `; auth_message=${safeAuthMessage}` : ''}`.slice(0, 200)
    } finally {
      clearTimeout(timeoutHandle)
      // A context can already be closed when Playwright aborts a timed-out
      // test. Cleanup must not mask the real result or prevent CSV checkpointing.
      await ctx.close().catch(() => {})
      writeReport(rows)
    }
    console.log(`Shard ${shardIndex + 1}: ${row.user_ref} => ${row.status}${row.failed_step ? ` | step=${row.failed_step}` : ''}${row.detail ? ` | detail=${row.detail}` : ''}`)
    await new Promise(r => setTimeout(r, 150))
  }

  writeReport(rows)

  const count = s => rows.filter(r => r.status === s).length
  console.log(`Shard ${shardIndex + 1}/${shardCount} | Total: ${rows.length} | PASS: ${count('PASS')} | FAIL: ${count('FAIL')} | TIMEOUT: ${count('TIMEOUT')} | SKIPPED_DISABLED: ${count('SKIPPED_DISABLED')} | NOT_TESTABLE: ${count('NOT_TESTABLE')}`)

  expect(rows.filter(r => ['FAIL', 'TIMEOUT'].includes(r.status)).map(r => r.user_ref), 'users that failed or timed out').toEqual([])
})
