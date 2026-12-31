import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

const MAIL_API_ORIGIN = (import.meta.env.VITE_MAIL_API_URL || 'https://mail-api.shopnoltd.dpdns.org').replace(/\/+$/, '')
const API_ORIGIN = (import.meta.env.VITE_API_URL || 'https://shopnoltd-unified-api-akda.onrender.com').replace(/\/+$/, '').replace(/\/api\/v1$/, '')

export default function MailManagement() {
  const [mailboxes, setMailboxes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lastLoaded, setLastLoaded] = useState(null)
  const [provisioning, setProvisioning] = useState([])
  const [provisioningError, setProvisioningError] = useState('')
  const [emailDomains, setEmailDomains] = useState([])
  const [domainError, setDomainError] = useState('')

  const load = useCallback(async () => {
    const token = localStorage.getItem('shopno_token')
    if (!token) {
      setError('Your sign-in session is unavailable. Please sign in again.')
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    try {
      const [mailResult, domainResult, provisioningResult] = await Promise.allSettled([
        fetch(`${MAIL_API_ORIGIN}/api/v1/mailboxes/mine`, {
          headers: { Accept: 'application/json', Authorization: `Bearer ${token}` },
          cache: 'no-store',
        }),
        fetch(`${MAIL_API_ORIGIN}/api/v1/domains/mine`, {
          headers: { Accept: 'application/json', Authorization: `Bearer ${token}` },
          cache: 'no-store',
        }),
        fetch(`${API_ORIGIN}/api/v1/users/me/provisioning`, {
          headers: { Accept: 'application/json', Authorization: `Bearer ${token}` },
          cache: 'no-store',
        }),
      ])

      if (mailResult.status === 'fulfilled' && mailResult.value.ok) {
        const data = await mailResult.value.json()
        if (!Array.isArray(data)) throw new Error('Email service returned an unexpected mailbox response.')
        setMailboxes(data)
        setError('')
      } else {
        const response = mailResult.status === 'fulfilled' ? mailResult.value : null
        setError(response?.status === 401
          ? 'Your session has expired. Please sign in again.'
          : response?.status === 503
            ? 'Mailbox hosting is not configured yet. Your account and existing email records are preserved; mailbox activation will be available after a supported hosting provider is connected.'
            : `Email service is temporarily unavailable${response ? ` (HTTP ${response.status})` : ''}. Provisioning status is shown separately when available.`)
      }

      if (domainResult.status === 'fulfilled' && domainResult.value.ok) {
        const data = await domainResult.value.json()
        if (!Array.isArray(data)) throw new Error('Email service returned an unexpected domain response.')
        setEmailDomains(data)
        setDomainError('')
      } else {
        const response = domainResult.status === 'fulfilled' ? domainResult.value : null
        setDomainError(response?.status === 401
          ? 'Your session has expired. Please sign in again.'
          : response?.status === 503
            ? 'Email-domain hosting is not configured yet. No domain was created; existing domains and DNS settings are unchanged.'
            : 'Email domain inventory is temporarily unavailable.')
      }

      if (provisioningResult.status === 'fulfilled' && provisioningResult.value.ok) {
        const data = await provisioningResult.value.json()
        setProvisioning(Array.isArray(data?.provisioning) ? data.provisioning : [])
        setProvisioningError('')
      } else {
        const response = provisioningResult.status === 'fulfilled' ? provisioningResult.value : null
        setProvisioningError(response?.status === 401
          ? 'Your session has expired. Please sign in again.'
          : 'Account provisioning status is temporarily unavailable.')
      }
      setLastLoaded(new Date())
    } catch (err) {
      setError(err?.message || 'Unable to load your mailboxes. Please retry.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  return (
    <main style={{ maxWidth: 1000, margin: '0 auto', padding: '32px 16px 80px', fontFamily: 'system-ui,sans-serif' }}>
      <header style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'flex-start', flexWrap: 'wrap' }}>
        <div>
          <h1 style={{ marginBottom: 6 }}>Email & Mailbox Management</h1>
          <p style={{ color: '#64748b', marginTop: 0 }}>View the mailboxes assigned to your Shopnoltd account. Your mailbox credentials are never displayed here.</p>
        </div>
        <button type="button" onClick={load} disabled={loading}>{loading ? 'Checking…' : 'Refresh'}</button>
      </header>

      {error && <section role="alert" style={{ padding: 16, margin: '16px 0', border: '1px solid #fed7aa', borderRadius: 12, background: '#fff7ed', color: '#9a3412' }}>
        <strong>Email service unavailable</strong><p>{error}</p>
        <button type="button" onClick={load} disabled={loading}>Retry</button>
      </section>}

      <section style={{ padding: 18, marginTop: 16, border: '1px solid #e2e8f0', borderRadius: 14, background: '#fff' }}>
        <h2 style={{ marginTop: 0 }}>Your email domain</h2>
        {domainError ? <p role="status" style={{ color: '#64748b' }}>{domainError}</p> :
          emailDomains.length === 0 ? <p style={{ color: '#64748b' }}>No email domain is assigned yet. Your account provisioning status is shown below.</p> :
          emailDomains.map((domain) => <div key={domain.id} style={{ padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
            <strong style={{ overflowWrap: 'anywhere' }}>{domain.name}</strong>
            <div style={{ color: '#64748b', marginTop: 4 }}>{domain.is_free ? 'Included free email domain' : 'Paid email domain'} · {domain.active ? 'Active' : 'Inactive'}</div>
          </div>)}
      </section>

      <section style={{ padding: 18, marginTop: 16, border: '1px solid #e2e8f0', borderRadius: 14, background: '#fff' }}>
        <h2 style={{ marginTop: 0 }}>Account provisioning</h2>
        {provisioningError ? <p role="status" style={{ color: '#64748b' }}>{provisioningError}</p> :
          provisioning.length === 0 ? <p style={{ color: '#64748b' }}>No provisioning status has been recorded yet. Refresh after signing in if you recently created your account.</p> :
          provisioning.map((item) => <div key={item.resource_type} style={{ padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}>
              <strong>{item.resource_type === 'subdomain' ? 'Free domain' : 'Included free email mailbox'}</strong>
              <span>{item.status === 'active' ? 'Active' : item.status === 'failed' ? 'Needs support' : item.status === 'processing' ? 'Processing' : 'Pending setup'}</span>
            </div>
            {item.message && <p role="status" style={{ color: '#64748b', margin: '6px 0 0' }}>{item.message}</p>}
          </div>)}
      </section>

      <section style={{ padding: 18, marginTop: 16, border: '1px solid #e2e8f0', borderRadius: 14, background: '#fff' }}>
        <h2 style={{ marginTop: 0 }}>Your assigned mailbox</h2>
        {loading ? <p role="status">Loading mailbox status…</p> :
          mailboxes.length === 0 ? <div>
            <p>No mailbox is currently assigned to this account.</p>
            <p style={{ color: '#64748b' }}>Check the account provisioning status above. A pending or failed status means the mailbox is not ready yet; do not use an unconfirmed address for sign-in or delivery.</p>
            <Link to="/notifications">Open account support</Link>
          </div> :
          mailboxes.map((mailbox) => <div key={mailbox.id || mailbox.address} style={{ padding: 14, marginTop: 10, border: '1px solid #e2e8f0', borderRadius: 10 }}>
            <div style={{ fontSize: 18, fontWeight: 700, overflowWrap: 'anywhere' }}>{mailbox.address}</div>
            <div style={{ color: '#64748b', marginTop: 6 }}>Status: {mailbox.active ? 'Active' : 'Inactive'} · {mailbox.is_free ? 'Included free mailbox' : 'Paid mailbox'} · Quota: {Number.isFinite(Number(mailbox.quota_mb)) ? `${mailbox.quota_mb} MB` : 'Not reported'}</div>
            {mailbox.active && <p><a href="https://webmail.shopnoltd.dpdns.org" target="_blank" rel="noopener noreferrer">Open secure webmail inbox ↗</a></p>}
          </div>)}
      </section>

      <section style={{ display: 'flex', flexWrap: 'wrap', gap: 12, marginTop: 16 }}>
        <Link to="/domain-management">Manage your free and paid domains →</Link>
        <Link to="/account">Manage profile & account →</Link>
        <Link to="/billing">Manage subscriptions & billing →</Link>
      </section>
      {lastLoaded && <p style={{ color: '#64748b', fontSize: 12 }}>Last checked: {lastLoaded.toLocaleString()}</p>}
    </main>
  )
}
