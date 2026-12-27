import React, { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { SERVICES, ADMIN_SERVICES } from '../data/serviceCatalog'
import { getRoles, isPlatformAdmin } from '../lib/jwt'
import { authenticatedRequest, getTransactions, getWallet } from '../lib/financialApi'
import { platformApi } from '../lib/platformApi'
import { clearAuthTokens } from '../lib/authSession'


function QuickLink({ service }) {
  const isInternal = service.url.startsWith('/')
  const CardLink = isInternal ? Link : 'a'
  const navigationProps = isInternal ? { to: service.url } : { href: service.url, target: '_blank', rel: 'noopener noreferrer' }
  return (
    <CardLink
      {...navigationProps}
      style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none', color: 'inherit', padding: '14px 16px', background: 'white', border: '1px solid #e2e8f0', borderRadius: 10 }}
    >
      <span style={{ fontSize: 22 }}>{service.icon}</span>
      <span style={{ fontWeight: 600, color: '#0f172a' }}>{service.name}</span>
    </CardLink>
  )
}

// Bound dashboard startup even when one upstream API never settles. Each panel
// is independent, so a slow optional service must not keep the whole workspace
// on the initial loading screen indefinitely.
function withTimeout(promise, label, timeoutMs = 10000) {
  let timer
  const timeout = new Promise((_, reject) => {
    timer = window.setTimeout(() => reject(new Error(`${label} timed out after ${Math.round(timeoutMs / 1000)} seconds`)), timeoutMs)
  })
  return Promise.race([promise, timeout]).finally(() => window.clearTimeout(timer))
}

// Only a valid array is evidence of a confirmed empty collection. Preserve null
// for malformed payloads so the dashboard never turns API contract drift into zero.
function asArrayOrNull(value) {
  if (Array.isArray(value)) return value
  if (value && Array.isArray(value.items)) return value.items
  if (value && Array.isArray(value.data)) return value.data
  return null
}

function requestError(result) {
  if (result.status === 'fulfilled') return null
  const reason = result.reason
  return reason?.message || String(reason || 'Request failed')
}

function Metric({ label, value, href, note }) {
  const body = (
    <div style={{ padding: 18, background: 'white', border: '1px solid #e2e8f0', borderRadius: 10, minHeight: 92, boxSizing: 'border-box' }}>
      <div style={{ color: '#64748b', fontSize: 13 }}>{label}</div>
      <div style={{ marginTop: 6, fontSize: 27, fontWeight: 800, color: '#0f172a' }}>{value}</div>
      {note && <div style={{ marginTop: 4, color: '#64748b', fontSize: 12 }}>{note}</div>}
    </div>
  )
  return href ? <Link to={href} style={{ textDecoration: 'none' }}>{body}</Link> : body
}

export default function Dashboard() {
  const navigate = useNavigate()
  const [me, setMe] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [wallet, setWallet] = useState(null)
  const [transactionCount, setTransactionCount] = useState(null)
  const [domains, setDomains] = useState(null)
  const [freeDomains, setFreeDomains] = useState(null)
  const [notifications, setNotifications] = useState(null)
  const [works, setWorks] = useState(null)
  const [platformConnections, setPlatformConnections] = useState(null)
  const [connectionHealth, setConnectionHealth] = useState(null)
  const [connectionSummaryData, setConnectionSummaryData] = useState(null)
  const [panelErrors, setPanelErrors] = useState({})
  const [refreshing, setRefreshing] = useState(false)
  const inFlight = useRef(false)

  async function loadDashboard({ silent = false } = {}) {
    if (inFlight.current) return
    inFlight.current = true
    const token = localStorage.getItem('shopno_token')
    if (!token) {
      inFlight.current = false
      setLoading(false)
      setError('Please log in.')
      return
    }

    if (!silent) {
      setRefreshing(true)
      setError(null)
    }
    try {
      const results = await Promise.allSettled([
        withTimeout(authenticatedRequest('/api/v1/users/me'), 'Profile request'),
        withTimeout(getWallet('USD'), 'Wallet request'),
        withTimeout(getTransactions(), 'Transactions request'),
        withTimeout(platformApi.notifications(), 'Notifications request'),
        withTimeout(platformApi.activeWorks(), 'Active works request'),
        withTimeout(platformApi.connectionsOverview(), 'Connections request'),
        withTimeout(authenticatedRequest('/api/v1/domains'), 'Domains request'),
        withTimeout(authenticatedRequest('/api/v1/free-domains/me'), 'Free domains request'),
      ])

      const [profile, walletResult, transactions, notificationResult, activeWorks, connectionResult, domainResult, freeDomainResult] = results
      // Only the signed-in identity endpoint can expire the whole browser
      // session. A downstream wallet, notification, domain or provider 401 is
      // a panel-level authorization failure and must not log the user out.
      const authExpired = profile.status === 'rejected' &&
        /session has expired|invalid authentication token|invalid token/i.test(profile.reason?.message || String(profile.reason || ''))
      if (authExpired) {
        clearAuthTokens(localStorage)
        setMe(null)
        setError('Your sign-in session has expired. Please sign in again.')
        navigate('/login', { replace: true })
        return
      }
      const connectionOverview = connectionResult.status === 'fulfilled' ? connectionResult.value : null
      const connectionRows = connectionOverview ? asArrayOrNull(connectionOverview.connections) : null
      const connectionStatus = connectionOverview?.health || null
      setConnectionHealth(connectionStatus)
      setConnectionSummaryData(connectionOverview?.summary || null)
      setPlatformConnections(connectionRows)
      setPanelErrors({
        profile: requestError(profile), wallet: requestError(walletResult),
        transactions: requestError(transactions), notifications: requestError(notificationResult),
        works: requestError(activeWorks),
        connections: requestError(connectionResult) || (connectionStatus?.status === 'degraded'
          ? 'Some platform connection services are temporarily unavailable. Available connection data is still shown.'
          : null),
        domains: requestError(domainResult), freeDomains: requestError(freeDomainResult),
      })
      if (connectionResult.status === 'fulfilled' && connectionRows === null) {
        setPanelErrors((current) => ({ ...current, connections: 'Unexpected response format (expected a connections list).' }))
      }
      if (profile.status === 'fulfilled') {
        setMe(profile.value)
      } else {
        // Keep the signed-in workspace usable when the profile facade is
        // temporarily unavailable; the other dashboard requests may still succeed.
        setMe({ email: 'Account', roles: [] })
        setError(`Profile unavailable: ${profile.reason?.message || 'Unable to load account details.'}`)
      }
      setWallet(walletResult.status === 'fulfilled' ? walletResult.value : null)
      const transactionRows = transactions.status === 'fulfilled' ? asArrayOrNull(transactions.value) : null
      setTransactionCount(transactionRows === null ? null : transactionRows.length)
      if (transactions.status === 'fulfilled' && transactionRows === null) {
        setPanelErrors((current) => ({ ...current, transactions: 'Unexpected response format (expected a list).' }))
      }
      const collections = [
        ['notifications', notificationResult, setNotifications],
        ['works', activeWorks, setWorks],
        ['domains', domainResult, setDomains], ['freeDomains', freeDomainResult, setFreeDomains],
      ]
      for (const [name, result, setter] of collections) {
        const rows = result.status === 'fulfilled' ? asArrayOrNull(result.value) : null
        setter(rows)
        if (result.status === 'fulfilled' && rows === null) {
          setPanelErrors((current) => ({ ...current, [name]: 'Unexpected response format (expected a list).' }))
        }
      }
    } catch (err) {
      console.error('Dashboard profile request failed:', err)
      const message = err.message || 'Unable to load dashboard.'
      if (message === 'Your session has expired. Please log in again.') {
        localStorage.removeItem('shopno_token')
        localStorage.removeItem('shopno_refresh_token')
        localStorage.removeItem('shopno_id_token')
        setError('Your session has expired. Please sign in again.')
      } else {
        setError(message)
      }
    } finally {
      inFlight.current = false
      if (!silent) setRefreshing(false)
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadDashboard()
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') void loadDashboard({ silent: true })
    }
    const timer = window.setInterval(refreshWhenVisible, 60000)
    document.addEventListener('visibilitychange', refreshWhenVisible)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', refreshWhenVisible)
    }
  }, [])

  if (loading) return <div style={{ padding: 32 }}>Loading your dashboard…</div>

  if (error && !me) {
    const sessionExpired = error === 'Your session has expired. Please sign in again.'
    return (
      <div style={{ padding: 32 }}>
        <h2>Dashboard unavailable</h2>
        <p>{error}</p>
        {sessionExpired ? (
          <button type="button" onClick={() => navigate('/login')}>Sign in again</button>
        ) : (
          <button type="button" onClick={loadDashboard}>Retry</button>
        )}
      </div>
    )
  }

  const isAdmin = isPlatformAdmin()
  // Show application roles from the validated login token when present; the
  // backend mirror is refreshed on /users/me, but older rows may be stale.
  const tokenAppRoles = getRoles().filter((role) =>
    ['platform_admin', 'admin', 'tenant_owner', 'customer'].includes(role),
  )
  const displayRoles = tokenAppRoles.length ? tokenAppRoles : (me.roles || [])
  // null means the API did not return data; an empty array means a confirmed zero.
  const activeDomains = domains === null ? null : domains.filter((domain) => String(domain.status || '').toLowerCase() === 'active').length
  const unreadNotifications = notifications === null ? null : notifications.filter((notification) => !notification.read && !notification.read_at).length
  const notificationCount = notifications === null ? null : notifications.length
  const activeWorkCount = works === null ? null : works.length
  const platformConnectionList = platformConnections || []
  const connectedPlatforms = connectionSummaryData?.configured_provider_count ?? new Set(platformConnectionList.map((connection) => connection.platform).filter(Boolean)).size
  const connectedProfileCount = connectionSummaryData?.connected_account_count ?? platformConnectionList.length
  const connectionSummary = platformConnections === null
    ? `Connection status unavailable${panelErrors.connections ? `: ${panelErrors.connections}` : ''}. Open the connections page to check.`
    : connectionHealth?.status === 'degraded'
      ? `${platformConnectionList.length} connection profile(s) available. Some provider data is temporarily unavailable; retry shortly.`
      : (connectedProfileCount
        ? connectedProfileCount + ' connected profile' + (connectedProfileCount === 1 ? '' : 's') + ' across ' + connectedPlatforms + ' configured platform' + (connectedPlatforms === 1 ? '' : 's') + '.'
        : 'Connect Google, Facebook, Instagram, YouTube, WhatsApp and other supported platforms.')

  return (
    <div style={{ maxWidth: 1180, margin: '0 auto', padding: 'clamp(28px, 6vw, 48px) clamp(14px, 4vw, 24px) 80px', fontFamily: 'system-ui, sans-serif' }}>
      {error && <div role="status" style={{ marginBottom: 16, padding: 12, borderRadius: 8, background: '#fff7ed', border: '1px solid #fed7aa', color: '#9a3412' }}>{error} Other available dashboard sections are still shown. <button type="button" onClick={loadDashboard} disabled={refreshing} style={{ marginLeft: 8 }}>Retry</button></div>}
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', flexWrap: 'wrap' }}>
        <div>
          <h1 style={{ marginBottom: 8 }}>Welcome, {me.email || me.id}</h1>
          <p style={{ color: '#64748b', marginTop: 0 }}>Tenant: {me.tenant_id || 'default'} · Roles: {displayRoles.join(', ') || 'No application role in token/profile'}</p>
        </div>
        <button type="button" onClick={loadDashboard} disabled={refreshing}>{refreshing ? 'Refreshing…' : 'Refresh dashboard'}</button>
      </div>

      {error && <div role="alert" style={{ marginTop: 16, padding: 12, borderRadius: 8, background: '#fff7ed', border: '1px solid #fed7aa', color: '#9a3412' }}>{error} Some optional dashboard panels may be unavailable; retry after the affected service is healthy.</div>}

      {isAdmin && <Link to="/admin" style={{ display: 'inline-block', marginTop: 12, marginBottom: 8, padding: '10px 16px', borderRadius: 8, background: '#0ea5e9', color: 'white', fontWeight: 600, textDecoration: 'none' }}>Open Admin Dashboard →</Link>}

      <section style={{ marginTop: 24 }}>
        <Link to="/connections" style={{ display: 'block', padding: 20, borderRadius: 12, background: '#f8fafc', border: '1px solid #cbd5e1', textDecoration: 'none', color: 'inherit' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
            <div>
              <h2 style={{ margin: 0 }}>🔗 Platform Connections</h2>
              <p style={{ margin: '7px 0 0', color: '#64748b' }}>
                {connectionSummary}
              </p>
            </div>
            <span style={{ padding: '10px 16px', borderRadius: 8, background: '#0f172a', color: 'white', fontWeight: 700 }}>{platformConnections === null ? 'View Connections →' : (platformConnectionList.length ? 'Manage Connections →' : 'Connect Platforms →')}</span>
          </div>
        </Link>
      </section>

      <section style={{ marginTop: 16 }}>
        <a
          href="https://auth.shopnoltd.dpdns.org/realms/shopnoltd/account/"
          target="_blank"
          rel="noopener noreferrer"
          style={{ display: 'block', padding: 20, borderRadius: 12, background: '#f8fafc', border: '1px solid #cbd5e1', textDecoration: 'none', color: 'inherit' }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
            <div>
              <h2 style={{ margin: 0 }}>🛡️ Account Security &amp; Two-Factor Authentication</h2>
              <p style={{ margin: '7px 0 0', color: '#64748b' }}>
                Manage your sign-in security in the Shopnoltd identity console. You can set up an authenticator app (TOTP), review sessions, and manage account credentials.
              </p>
            </div>
            <span style={{ padding: '10px 16px', borderRadius: 8, background: '#0f172a', color: 'white', fontWeight: 700 }}>Manage Security ↗</span>
          </div>
        </a>
      </section>

      <section style={{ marginTop: 28 }}>
        <h2>Account overview</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12, marginTop: 14 }}>
          <Metric label="USD wallet" value={wallet?.balance ?? '—'} href="/wallet" note={panelErrors.wallet ? `Unavailable: ${panelErrors.wallet}` : 'Available balance'} />
          <Metric label="Transactions" value={transactionCount ?? '—'} href="/transactions" note={transactionCount === null ? `Data unavailable${panelErrors.transactions ? `: ${panelErrors.transactions}` : ''}` : undefined} />
          <Metric label="Active works" value={activeWorkCount ?? '—'} href="/my-active-work" note={activeWorkCount === null ? `Data unavailable${panelErrors.works ? `: ${panelErrors.works}` : ''}` : undefined} />
          <Metric label="Registered domains" value={activeDomains ?? '—'} href="/domain-management" note={activeDomains === null ? `Data unavailable${panelErrors.domains ? `: ${panelErrors.domains}` : ''}` : undefined} />
          <Metric label="Notifications" value={notificationCount === null ? '—' : (unreadNotifications || notificationCount)} href="/notifications" note={notificationCount === null ? `Data unavailable${panelErrors.notifications ? `: ${panelErrors.notifications}` : ''}` : (unreadNotifications ? `${unreadNotifications} unread` : 'All caught up')} />
        </div>
      </section>

      <section style={{ marginTop: 32 }}>
        <h2>Financial overview</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 12, marginTop: 14 }}>
          <Link to="/wallet" style={{ padding: 18, background: 'white', border: '1px solid #e2e8f0', borderRadius: 10, textDecoration: 'none', color: 'inherit' }}><div style={{ color: '#64748b', fontSize: 14 }}>USD wallet</div><div style={{ fontSize: 28, fontWeight: 800 }}>{wallet?.balance ?? '—'}</div></Link>
          <Link to="/transactions" style={{ padding: 18, background: 'white', border: '1px solid #e2e8f0', borderRadius: 10, textDecoration: 'none', color: 'inherit' }}><div style={{ color: '#64748b', fontSize: 14 }}>Transactions</div><div style={{ fontSize: 28, fontWeight: 800 }}>{transactionCount ?? '—'}</div></Link>
          <Link to="/checkout" style={{ padding: 18, background: '#0ea5e9', borderRadius: 10, textDecoration: 'none', color: 'white', fontWeight: 700 }}>Open checkout →</Link>
          <Link to="/exchange" style={{ padding: 18, background: '#0f172a', borderRadius: 10, textDecoration: 'none', color: 'white', fontWeight: 700 }}>Exchange currencies →</Link>
        </div>
      </section>

      <section style={{ marginTop: 32 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}><h2 style={{ marginBottom: 0 }}>Domains</h2><Link to="/domain-management">Manage domains →</Link></div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 12, marginTop: 14 }}>
          <Metric label="Paid domains" value={domains === null ? '—' : domains.length} href="/domain-management" note={domains === null ? `Data unavailable${panelErrors.domains ? `: ${panelErrors.domains}` : ''}` : undefined} />
          <Metric label="Free Shopnoltd subdomains" value={freeDomains === null ? '—' : freeDomains.length} href="/domain-management" note={freeDomains === null ? `Data unavailable${panelErrors.freeDomains ? `: ${panelErrors.freeDomains}` : ''}` : undefined} />
          <Link to="/domain-registration" style={{ padding: 18, borderRadius: 10, background: '#075985', color: 'white', textDecoration: 'none', fontWeight: 700 }}>Register a domain →</Link>
        </div>
      </section>

      <section style={{ marginTop: 40 }}>
        <h2>Your services</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginTop: 14 }}>{SERVICES.map((service) => <QuickLink key={service.name} service={service} />)}</div>
      </section>

      {isAdmin && <section style={{ marginTop: 40 }}><h2>Administration</h2><div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12, marginTop: 14 }}>{ADMIN_SERVICES.map((service) => <QuickLink key={service.name} service={service} />)}</div></section>}
    </div>
  )
}
