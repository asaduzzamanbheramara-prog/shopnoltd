import { tryRefresh } from './tokenRefresh'
import { decodeToken } from './jwt'

const AI_PLATFORM_BASE = (
  import.meta.env.VITE_AI_PLATFORM_URL || 'https://ai-platform.shopnoltd.dpdns.org'
).replace(/\/+$/, '')

function clearSession() {
  localStorage.removeItem('shopno_token')
  localStorage.removeItem('shopno_refresh_token')
}

async function currentToken() {
  let jwt = localStorage.getItem('shopno_token')
  if (!jwt) throw new Error('Authentication required. Please log in.')

  const claims = decodeToken(jwt)
  if (typeof claims?.exp === 'number' && claims.exp <= Math.floor(Date.now() / 1000) + 60) {
    const refreshed = await tryRefresh()
    if (refreshed) jwt = refreshed
  }
  return jwt
}

function parseBody(text) {
  if (!text) return null
  try { return JSON.parse(text) } catch { return text }
}

function detailMessage(data, fallback) {
  const detail = data && typeof data === 'object'
    ? data.detail ?? data.message
    : data
  return typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : fallback
}

async function fetchAuthenticated(path, options, token) {
  const headers = {
    Accept: 'application/json',
    Authorization: `Bearer ${token}`,
    ...(options.body && !(options.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}),
    ...(options.headers || {}),
  }
  return fetch(`${AI_PLATFORM_BASE}${path}`, { ...options, headers })
}

function withInferenceRequestId(path, options = {}) {
  const meteredEndpoint = /^\/api\/v1\/(?:inference(?:\/stream)?|ai\/corrections\/(?:propose|fix))$/.test(path)
  if (!meteredEndpoint || typeof options.body !== 'string') return options
  try {
    const body = JSON.parse(options.body)
    if (!body || typeof body !== 'object' || Array.isArray(body)) return options
    if (!body.request_id) body.request_id = crypto.randomUUID()
    return { ...options, body: JSON.stringify(body) }
  } catch {
    return options
  }
}

export async function aiPlatformRequest(path, options = {}) {
  options = withInferenceRequestId(path, options)
  let jwt = await currentToken()
  let response = await fetchAuthenticated(path, options, jwt)

  if (response.status === 401) {
    const refreshed = await tryRefresh()
    if (!refreshed) {
      clearSession()
      throw new Error('Your session has expired. Please log in again.')
    }
    jwt = refreshed
    response = await fetchAuthenticated(path, options, jwt)
  }

  const text = await response.text()
  const data = parseBody(text)
  if (response.status === 401) {
    clearSession()
    throw new Error('Your session has expired. Please log in again.')
  }
  if (!response.ok) {
    throw new Error(detailMessage(data, `AI Platform request failed (${response.status})`))
  }
  return data
}

export async function aiPlatformStreamRequest(path, options = {}) {
  options = withInferenceRequestId(path, options)
  let jwt = await currentToken()
  const makeRequest = (token) => fetch(`${AI_PLATFORM_BASE}${path}`, {
    ...options,
    headers: {
      Accept: 'text/event-stream',
      Authorization: `Bearer ${token}`,
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {}),
    },
  })

  let response = await makeRequest(jwt)
  if (response.status === 401) {
    const refreshed = await tryRefresh()
    if (!refreshed) {
      clearSession()
      throw new Error('Your session has expired. Please log in again.')
    }
    jwt = refreshed
    response = await makeRequest(jwt)
  }

  if (response.status === 401) {
    clearSession()
    throw new Error('Your session has expired. Please log in again.')
  }
  if (!response.ok) {
    let data = null
    try { data = await response.clone().json() } catch {}
    throw new Error(detailMessage(data, `AI stream request failed (${response.status})`))
  }
  return response
}
