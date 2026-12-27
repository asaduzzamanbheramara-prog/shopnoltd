import { KEYCLOAK_CLIENT_ID, KEYCLOAK_REALM, KEYCLOAK_URL } from '../config.js'
import { isRefreshSessionCurrent } from './authSession.js'

const TOKEN_URL = `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect/token`

// Keycloak refresh-token rotation means concurrent refresh requests can invalidate
// each other. Keep one refresh request in flight and let all callers share it.
let refreshPromise = null
let refreshPromiseToken = null

// Scope cross-tab refresh locks to the originating account session.
function refreshLockName(token) {
  let hash = 14695981039346656037n
  for (const byte of new TextEncoder().encode(token)) {
    hash ^= BigInt(byte)
    hash = BigInt.asUintN(64, hash * 1099511628211n)
  }
  return 'shopnoltd-keycloak-refresh-' + hash.toString(16)
}

export async function tryRefresh() {
  const refreshToken = localStorage.getItem('shopno_refresh_token')
  if (!refreshToken) return null
  if (refreshPromise && refreshPromiseToken === refreshToken) return refreshPromise

  const requestRefreshToken = refreshToken
  refreshPromiseToken = requestRefreshToken
  const requestPromise = (async () => {
    try {
      // Web Locks coordinate refresh-token rotation across separate tabs.
      // A per-tab promise alone cannot prevent two tabs from redeeming the
      // same Keycloak refresh token at once.
      const refreshUnderLock = async () => {
        const currentRefreshToken = localStorage.getItem('shopno_refresh_token')
        if (!currentRefreshToken) return null
        // Another tab may have completed the rotation while this tab waited.
        // Reuse its newly stored access token instead of redeeming the old one.
        if (currentRefreshToken !== requestRefreshToken) {
          return localStorage.getItem('shopno_token')
        }
        return performRefresh(currentRefreshToken)
      }

      const performRefresh = async (activeRefreshToken) => {

      // A refresh can finish after logout or after another user signs in on the
      // same browser. Never let an older session overwrite the newer session.
      const isStillCurrentSession = () =>
        isRefreshSessionCurrent(activeRefreshToken, localStorage.getItem('shopno_refresh_token'))

      const res = await fetch(TOKEN_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({
          grant_type: 'refresh_token',
          client_id: KEYCLOAK_CLIENT_ID,
          refresh_token: activeRefreshToken,
        }),
      })

      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        // A revoked/expired refresh token is terminal; clear stale local auth.
        // Preserve tokens on transient server/network errors so users can retry.
        if ((res.status === 400 || res.status === 401) &&
            ['invalid_grant', 'invalid_token'].includes(data.error) &&
            isStillCurrentSession()) {
          localStorage.removeItem('shopno_token')
          localStorage.removeItem('shopno_refresh_token')
          localStorage.removeItem('shopno_id_token')
        }
        return null
      }
      if (!data.access_token || !isStillCurrentSession()) return null

      localStorage.setItem('shopno_token', data.access_token)

      // Keycloak may rotate the refresh token, but it may also omit it.
      // Preserve the existing refresh token when no replacement is returned.
      if (data.refresh_token) {
        localStorage.setItem('shopno_refresh_token', data.refresh_token)
      }
      if (data.id_token) {
        localStorage.setItem('shopno_id_token', data.id_token)
      }

      return data.access_token
      }

      const locks = globalThis.navigator?.locks
      return locks?.request
        ? await locks.request(refreshLockName(requestRefreshToken), refreshUnderLock)
        : await refreshUnderLock()
    } catch {
      return null
    } finally {
      // Do not clear a newer user's in-flight refresh promise.
      if (refreshPromiseToken === requestRefreshToken) {
        refreshPromise = null
        refreshPromiseToken = null
      }
    }
  })()

  refreshPromise = requestPromise
  return requestPromise
}

export function scheduleTokenRefresh() {
  const id = setInterval(tryRefresh, 2 * 60 * 1000) // refresh well before the short-lived access token expires
  return () => clearInterval(id)
}
