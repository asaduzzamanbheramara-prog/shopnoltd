import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

const MAIL_API_ORIGIN = (import.meta.env.VITE_MAIL_API_URL || 'https://mail-api.shopnoltd.dpdns.org').replace(/\/+$/, '')

export default function MailManagement() {
  const [mailboxes, setMailboxes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lastLoaded, setLastLoaded] = useState(null)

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
      const response = await fetch(`${MAIL_API_ORIGIN}/api/v1/mailboxes/mine`, {
        headers: { Accept: 'application/json', Authorization: `Bearer ${token}` },
        cache: 'no-store',
      })
      if (!response.ok) {
        const detail = await response.text()
        throw new Error(response.status === 401 ? 'Your session has expired. Please sign in again.' : `Email service returned HTTP ${response.status}.${detail ? ' Please retry later.' : ''}`)
      }
      const data = await response.json()
      if (!Array.isArray(data)) throw new Error('Email service returned an unexpected mailbox response.')
      setMailboxes(data)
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
        <h2 style={{ marginTop: 0 }}>Your assigned mailbox</h2>
        {loading ? <p role="status">Loading mailbox status…</p> :
          mailboxes.length === 0 ? <div>
            <p>No active mailbox is currently assigned to this account.</p>
            <p style={{ color: '#64748b' }}>This does not mean provisioning is complete. If you expected your included free mailbox, contact Shopnoltd support so the account's provisioning status can be checked.</p>
            <Link to="/notifications">Open account support</Link>
          </div> :
          mailboxes.map((mailbox) => <div key={mailbox.id || mailbox.address} style={{ padding: 14, marginTop: 10, border: '1px solid #e2e8f0', borderRadius: 10 }}>
            <div style={{ fontSize: 18, fontWeight: 700, overflowWrap: 'anywhere' }}>{mailbox.address}</div>
            <div style={{ color: '#64748b', marginTop: 6 }}>Status: {mailbox.active ? 'Active' : 'Inactive'} · Quota: {Number.isFinite(Number(mailbox.quota_mb)) ? `${mailbox.quota_mb} MB` : 'Not reported'}</div>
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
