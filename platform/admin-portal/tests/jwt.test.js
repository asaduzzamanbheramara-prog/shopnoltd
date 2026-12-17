import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { isPlatformAdmin } from '../src/lib/jwt.js'

let storedToken = null
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: { getItem: (key) => key === 'shopno_token' ? storedToken : null },
})
function tokenWith(claims) {
  return `header.${Buffer.from(JSON.stringify(claims)).toString('base64url')}.signature`
}
beforeEach(() => { storedToken = null })

test('realm platform_admin grants admin portal access', () => {
  storedToken = tokenWith({ realm_access: { roles: ['platform_admin'] } })
  assert.equal(isPlatformAdmin(), true)
})
test('client-scoped platform_admin does not grant admin portal access', () => {
  storedToken = tokenWith({ resource_access: { 'api-service': { roles: ['platform_admin'] } } })
  assert.equal(isPlatformAdmin(), false)
})
test('explicit empty realm_roles block aggregate role fallback', () => {
  storedToken = tokenWith({ roles: ['platform_admin'], realm_roles: [], resource_access: { 'api-service': { roles: ['platform_admin'] } } })
  assert.equal(isPlatformAdmin(), false)
})
test('ordinary admin role does not imply platform_admin', () => {
  storedToken = tokenWith({ realm_access: { roles: ['admin'] } })
  assert.equal(isPlatformAdmin(), false)
})
