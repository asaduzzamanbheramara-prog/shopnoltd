import { tryRefresh } from './tokenRefresh'
import { clearAuthTokens } from './authSession'

// Keep browser business traffic on the unified API origin. Older builds
// only set VITE_API_URL or VITE_API_BASE_URL, so retain those aliases while
// allowing an explicit VITE_API_BASE override for local/test environments.
const API_BASE = (
  import.meta.env.VITE_API_BASE
  || import.meta.env.VITE_API_BASE_URL
  || import.meta.env.VITE_API_URL
  || 'https://shopnoltd-unified-api-akda.onrender.com'
).replace(/\/+$/, '')
const STORAGE_PUBLIC_API = import.meta.env.VITE_STORAGE_API_URL || 'https://storage-service.shopnoltd.dpdns.org'
const MAIL_API_BASE = (import.meta.env.VITE_MAIL_API_URL || 'https://mail-api.shopnoltd.dpdns.org').replace(/\\/+$/, '')

async function request(path, options = {}) {
  let token = localStorage.getItem('shopno_token')
  let response

  for (let attempt = 0; attempt < 2; attempt += 1) {
    const headers = { ...(options.headers || {}) }
    if (options.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json'
    if (token) headers.Authorization = `Bearer ${token}`

    response = await fetch(`${API_BASE}${path}`, { ...options, headers })

    // Keycloak access tokens are intentionally short-lived. Retry one time
    // after a 401 using the single-flight refresh helper so concurrent API
    // calls cannot invalidate each other's rotated refresh token.
    if (response.status !== 401 || attempt === 1) break
    const refreshed = await tryRefresh()
    if (!refreshed) break
    token = refreshed
  }

  const text = await response.text(); let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (response.status === 401) {
    // Only the identity endpoint can invalidate the browser session. A
    // downstream service may reject a valid web-client token while its
    // verifier/configuration is being reconciled; keep the signed-in shell
    // available and surface that service's authorization error locally.
    if (path === '/api/v1/users/me') clearAuthTokens(localStorage)
    throw new Error(path === '/api/v1/users/me'
      ? 'Your session has expired. Please sign in again.'
      : 'This Shopnoltd service rejected the request (401). Your sign-in session has been preserved.')
  }
  if (!response.ok) {
    const detail = data?.detail || data?.message || text || `Request failed (${response.status})`
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return data
}

// Storage mutations are unified through the API service. Public object URLs
// may still point at the public storage endpoint so published images remain
// cacheable without requiring a bearer token on every <img> request.
async function storageRequest(path, options = {}) {
  let token = localStorage.getItem('shopno_token')
  let response

  for (let attempt = 0; attempt < 2; attempt += 1) {
    const headers = { ...(options.headers || {}) }
    if (token) headers.Authorization = `Bearer ${token}`
    response = await fetch(`${API_BASE}/api/v1/storage${path}`, { ...options, headers })
    if (response.status !== 401 || attempt === 1) break
    const refreshed = await tryRefresh()
    if (!refreshed) break
    token = refreshed
  }

  const text = await response.text(); let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (response.status === 401) {
    // A storage authorization failure is not proof that the OIDC session ended.
    throw new Error('Storage service rejected the request (401). Your sign-in session has been preserved.')
  }
  if (!response.ok) {
    const detail = data?.detail || data?.message || text || `Storage request failed (${response.status})`
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return data
}

function storageKeyFromBlogUrl(url) {
  try {
    const parsed = new URL(url, STORAGE_PUBLIC_API)
    const prefix = '/api/v1/objects/public/shopno-blog/'
    if (!parsed.pathname.startsWith(prefix)) return null
    return decodeURIComponent(parsed.pathname.slice(prefix.length))
  } catch { return null }
}

export const platformApi = {
  me: () => request('/api/v1/users/me'),
  completeMailboxAction: async (purpose, body) => {
    const endpoint = purpose === 'activation' ? 'activate' : purpose === 'password_reset' ? 'reset-password' : null
    if (!endpoint) throw new Error('Invalid mailbox action')
    const response = await fetch(`${MAIL_API_BASE}/api/v1/mailboxes/actions/${endpoint}`, {
      method: 'POST',
      mode: 'cors',
      credentials: 'omit',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(body),
    })
    const text = await response.text()
    let data = null
    try { data = text ? JSON.parse(text) : null } catch { data = text }
    if (!response.ok) {
      const detail = data?.detail || data?.message || text || `Mail request failed (${response.status})`
      throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
    }
    return data
  },
  analyticsVisitors: (days = 30, limit = 25) => request(`/api/v1/analytics/reports/visitors?days=${encodeURIComponent(days)}&limit=${encodeURIComponent(limit)}`),
  referralMe: () => request('/api/v1/referrals/me'),
  claimReferral: (referral_code, profile_category = null) => request('/api/v1/referrals/claim', { method: 'POST', body: JSON.stringify({ referral_code, profile_category }) }),
  referralPolicy: () => request('/api/v1/referrals/admin/policy'),
  setReferralPolicy: (body) => request('/api/v1/referrals/admin/policy', { method: 'PUT', body: JSON.stringify(body) }),
  referralRewards: () => request('/api/v1/referrals/admin/rewards'),
  serviceOrders: () => request('/api/v1/service-orders'),
  createServiceOrder: (body) => request('/api/v1/service-orders', { method: 'POST', body: JSON.stringify(body) }),
  acceptServiceOrder: (id) => request(`/api/v1/service-orders/${encodeURIComponent(id)}/accept`, { method: 'POST' }),
  declineServiceOrder: (id) => request(`/api/v1/service-orders/${encodeURIComponent(id)}/decline`, { method: 'POST' }),
  adminServiceOrders: (status = '') => request('/api/v1/service-orders/admin/list' + (status ? `?status=${encodeURIComponent(status)}` : '')),
  quoteServiceOrder: (id, body) => request(`/api/v1/service-orders/admin/${encodeURIComponent(id)}/quote`, { method: 'POST', body: JSON.stringify(body) }),
  cancelServiceOrder: (id) => request(`/api/v1/service-orders/admin/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  integrationCatalog: (category = '', q = '') => request('/api/v1/integrations/catalog' + (category || q ? `?${new URLSearchParams({ ...(category ? { category } : {}), ...(q ? { q } : {}) })}` : '')),
  connectionsOverview: () => request('/api/v1/connections/overview'),
  omnichannelProviders: () => request('/api/v1/omnichannel/providers'),
  googleAnalyticsReport: (params = {}) => request('/api/v1/omnichannel/oauth/reports/ga4?' + new URLSearchParams(params)),
  googleSearchConsoleReport: (params = {}) => request('/api/v1/omnichannel/oauth/reports/search-console?' + new URLSearchParams(params)),
  omnichannelOAuthStatus: () => request('/api/v1/omnichannel/oauth/status'),
  omnichannelOAuthAuthorizeUrl: (provider, platform) => request('/api/v1/omnichannel/oauth/authorize-url/' + encodeURIComponent(provider) + '/' + encodeURIComponent(platform)),
  omnichannelOAuthPending: (id) => request('/api/v1/omnichannel/oauth/pending/' + encodeURIComponent(id)),
  omnichannelOAuthSelect: (id, account_ids) => request('/api/v1/omnichannel/oauth/pending/' + encodeURIComponent(id) + '/select', { method: 'POST', body: JSON.stringify({ account_ids: Array.isArray(account_ids) ? account_ids : [account_ids] }) }),
  omnichannelCapabilities: () => request('/api/v1/omnichannel/capabilities'),
  omnichannelConnections: () => request('/api/v1/omnichannel/connections'),
  omnichannelLeads: (status = '', limit = 50) => request('/api/v1/omnichannel/leads' + `?${new URLSearchParams({ ...(status ? { status } : {}), limit: String(limit) })}`),
  createOmnichannelLead: (body) => request('/api/v1/omnichannel/leads', { method: 'POST', body: JSON.stringify(body) }),
  updateOmnichannelLead: (id, body) => request(`/api/v1/omnichannel/leads/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(body) }),
  omnichannelQueueAction: (body) => request('/api/v1/omnichannel/actions', { method: 'POST', body: JSON.stringify(body) }),
  addOmnichannelConnection: (body) => request('/api/v1/omnichannel/connections', { method: 'POST', body: JSON.stringify(body) }),
  getOmnichannelConnection: (id) => request(`/api/v1/omnichannel/connections/${encodeURIComponent(id)}`),
  updateOmnichannelConnection: (id, body) => request(`/api/v1/omnichannel/connections/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteOmnichannelConnection: (id) => request(`/api/v1/omnichannel/connections/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  currencies: () => request('/api/v2/currencies'),
  feed: () => request('/api/v2/social/feed'), globalFeed: () => request('/api/v2/social/global'),
  createPost: (content, visibility = 'public', media = []) => request('/api/v2/social/posts', { method: 'POST', body: JSON.stringify({ content, visibility, media }) }),
  post: (id) => request(`/api/v2/social/posts/${id}`), isLiked: (id) => request(`/api/v2/social/posts/${id}/like`), like: (id) => request(`/api/v2/social/posts/${id}/like`, { method: 'POST' }), unlike: (id) => request(`/api/v2/social/posts/${id}/like`, { method: 'DELETE' }),
  isSaved: (id) => request(`/api/v2/social/posts/${id}/saved`), savePost: (id) => request(`/api/v2/social/posts/${id}/saved`, { method: 'PUT' }), unsavePost: (id) => request(`/api/v2/social/posts/${id}/saved`, { method: 'DELETE' }), savedPosts: () => request('/api/v2/social/saved-posts'),
  share: (id, target = 'internal') => request(`/api/v2/social/posts/${id}/share`, { method: 'POST', body: JSON.stringify({ target }) }), view: (id) => request(`/api/v2/social/posts/${id}/view`, { method: 'POST' }), views: (id) => request(`/api/v2/social/posts/${id}/views`),
  comments: (id) => request(`/api/v2/social/posts/${id}/comments`), comment: (id, body) => request(`/api/v2/social/posts/${id}/comments`, { method: 'POST', body: JSON.stringify({ body }) }),
  follow: (userId) => request(`/api/v2/social/users/${encodeURIComponent(userId)}/follow`, { method: 'POST' }), unfollow: (userId) => request(`/api/v2/social/users/${encodeURIComponent(userId)}/follow`, { method: 'DELETE' }), following: () => request('/api/v2/social/following'), followers: () => request('/api/v2/social/followers'), notifications: () => request('/api/v1/notifications'),
  blog: () => request('/api/v2/blog'), blogPost: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}`), blogLikes: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/likes`), likeBlog: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/like`, { method: 'POST' }), unlikeBlog: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/like`, { method: 'DELETE' }), blogComments: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/comments`), blogShares: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/shares`), shareBlog: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/share`, { method: 'POST' }), blogSaved: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/saved`), saveBlog: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/saved`, { method: 'PUT' }), unsaveBlog: (slug) => request(`/api/v2/blog/${encodeURIComponent(slug)}/saved`, { method: 'DELETE' }), savedBlogs: () => request('/api/v2/blog/saved'), addBlogComment: (slug, body) => request(`/api/v2/blog/${encodeURIComponent(slug)}/comments`, { method: 'POST', body: JSON.stringify({ body }) }), myBlog: () => request('/api/v2/blog/mine'), adminBlog: () => request('/api/v2/blog/admin'), createBlogPost: (body) => request('/api/v2/blog', { method: 'POST', body: JSON.stringify(body) }), updateBlogPost: (id, body) => request(`/api/v2/blog/${id}`, { method: 'PUT', body: JSON.stringify(body) }), deleteBlogPost: (id) => request(`/api/v2/blog/${id}`, { method: 'DELETE' }),
  uploadBlogCover: async (file) => {
    const allowedImageTypes = new Set(['image/jpeg', 'image/png', 'image/webp', 'image/gif'])
    if (!file || !allowedImageTypes.has(file.type)) throw new Error('Please choose a JPEG, PNG, WebP, or GIF image')
    if (file.size > 8 * 1024 * 1024) throw new Error('Image must be 8 MB or smaller')
    const token = localStorage.getItem('shopno_token'); if (!token) throw new Error('Authentication required')
    const extension = (file.name.split('.').pop() || 'jpg').toLowerCase().replace(/[^a-z0-9]/g, '') || 'jpg'
    const user = await request('/api/v1/users/me'); const owner = encodeURIComponent(user?.id || user?.sub || 'user'); const key = `blog/${owner}/${crypto.randomUUID()}.${extension}`
    const form = new FormData(); form.append('file', file)
    const result = await storageRequest(`/objects/shopno-blog/${key}`, { method: 'PUT', body: form })
    return { ...result, url: `${STORAGE_PUBLIC_API}${result.url}` }
  },
  deleteBlogCover: async (url) => { const key = storageKeyFromBlogUrl(url); if (!key) return { ok: true }; return storageRequest(`/objects/shopno-blog/${key}`, { method: 'DELETE' }) },
  wallet: (currency) => request(`/api/v1/wallet?currency=${encodeURIComponent(currency)}`), walletLedger: (currency) => request(`/api/v1/wallet/ledger?currency=${encodeURIComponent(currency)}`), transferBalance: (body) => request('/api/v1/transfers', { method: 'POST', body: JSON.stringify(body) }),
  workBalanceSummary: () => request('/api/v3/work/balance-summary'),
  works: (status = 'open') => request(`/api/v2/works?status=${encodeURIComponent(status)}`), adminWorks: (status = 'all') => request(`/api/v2/admin/works?status=${encodeURIComponent(status)}`), adminWorkSubmissions: () => request('/api/v2/admin/submissions'), moderateWork: (id, body) => request(`/api/v2/admin/works/${encodeURIComponent(id)}/moderate`, { method: 'POST', body: JSON.stringify(body) }), work: (id) => request(`/api/v2/works/${encodeURIComponent(id)}`), createWork: (body) => request('/api/v2/works', { method: 'POST', body: JSON.stringify(body) }), updateWork: (id, body) => request(`/api/v2/works/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(body) }), publishWork: (id) => request(`/api/v2/works/${encodeURIComponent(id)}/publish`, { method: 'POST' }), closeWork: (id) => request(`/api/v2/works/${encodeURIComponent(id)}/close`, { method: 'POST' }),
  activeWorks: () => request('/api/v2/works/active/me'), submissions: () => request('/api/v2/submissions/me'), creatorSubmissions: () => request('/api/v2/works/created/me/submissions'), acceptWork: (id) => request(`/api/v2/works/${id}/accept`, { method: 'POST' }), submitWork: (id, proof) => request(`/api/v2/works/${id}/submit`, { method: 'POST', body: JSON.stringify({ proof }) }), reviewSubmission: (id, decision, note) => request(`/api/v2/submissions/${id}/review`, { method: 'POST', body: JSON.stringify({ decision, note }) }),
  workRatings: (id) => request(`/api/v2/works/${encodeURIComponent(id)}/ratings`), rateWork: (id, body) => request(`/api/v2/works/${encodeURIComponent(id)}/ratings`, { method: 'POST', body: JSON.stringify(body) }), profileRatings: (userId) => request(`/api/v2/profiles/${encodeURIComponent(userId)}/ratings`),
  workConfig: (id) => request(`/api/v3/work/${encodeURIComponent(id)}/config`), saveWorkConfig: (id, body) => request(`/api/v3/work/${encodeURIComponent(id)}/config`, { method: 'PUT', body: JSON.stringify(body) }),
  createWorkSession: (id) => request(`/api/v3/work/${encodeURIComponent(id)}/sessions`, { method: 'POST' }), workSession: (id) => request(`/api/v3/work/sessions/${encodeURIComponent(id)}`), startWorkSession: (id) => request(`/api/v3/work/sessions/${encodeURIComponent(id)}/start`, { method: 'POST' }), heartbeatWorkSession: (id, body) => request(`/api/v3/work/sessions/${encodeURIComponent(id)}/heartbeat`, { method: 'POST', body: JSON.stringify(body) }), recordWorkEvent: (id, body) => request(`/api/v3/work/sessions/${encodeURIComponent(id)}/event`, { method: 'POST', body: JSON.stringify(body) }), addWorkEvidence: (id, body) => request(`/api/v3/work/sessions/${encodeURIComponent(id)}/evidence`, { method: 'POST', body: JSON.stringify(body) }), workEvidence: (id) => request(`/api/v3/work/${encodeURIComponent(id)}/evidence`), editWorkEvidence: (id, body) => request(`/api/v3/work/evidence/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify(body) }), deleteWorkEvidence: (id) => request(`/api/v3/work/evidence/${encodeURIComponent(id)}`, { method: 'DELETE' }), finishWorkSession: (id) => request(`/api/v3/work/sessions/${encodeURIComponent(id)}/finish`, { method: 'POST' }), submitWorkSession: (id) => request(`/api/v3/work/sessions/${encodeURIComponent(id)}/submit`, { method: 'POST' }), approveVerifiedSubmission: (id) => request(`/api/v3/work/submissions/${encodeURIComponent(id)}/approve`, { method: 'POST' }), rejectVerifiedSubmission: (id, note) => request(`/api/v3/work/submissions/${encodeURIComponent(id)}/reject`, { method: 'POST', body: JSON.stringify({ note }) }),
}
