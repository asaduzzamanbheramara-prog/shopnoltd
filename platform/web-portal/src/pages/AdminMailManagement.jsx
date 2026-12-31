import { useCallback, useEffect, useMemo, useState } from 'react'

const API_ORIGIN = (import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL || 'https://shopnoltd-unified-api-akda.onrender.com').replace(/\/+$/, '').replace(/\/api\/v1$/, '')
const MAIL_API_ORIGIN = (import.meta.env.VITE_MAIL_API_URL || 'https://mail-api.shopnoltd.dpdns.org').replace(/\/+$/, '')
const card = { border: '1px solid #334155', borderRadius: 12, padding: 16, background: '#111827', color: '#e5e7eb' }

function authHeaders(json = false) {
  const token = localStorage.getItem('shopno_token')
  if (!token) throw new Error('Admin session is unavailable. Sign in again.')
  return { Accept: 'application/json', ...(json ? { 'Content-Type': 'application/json' } : {}), Authorization: `Bearer ${token}` }
}

async function request(origin, path, options = {}) {
  const response = await fetch(`${origin}${path}`, {
    ...options,
    headers: { ...authHeaders(Boolean(options.body)), ...(options.headers || {}) },
    cache: 'no-store',
  })
  const raw = await response.text()
  let data
  try { data = raw ? JSON.parse(raw) : null } catch { data = raw }
  if (!response.ok) throw new Error(data?.detail || data?.message || `HTTP ${response.status}`)
  return data
}

// The OAuth admin endpoint caps each page at 500. Fetch every page so users
// beyond the first page can also receive their domain/mailbox entitlements.
async function loadAllUsers() {
  const pageSize = 500
  const maxUsers = 10000
  const all = []
  for (let offset = 0; offset < maxUsers; offset += pageSize) {
    const rows = await request(API_ORIGIN, `/api/v1/users?limit=${pageSize}&offset=${offset}`)
    if (!Array.isArray(rows)) throw new Error('User directory returned an unexpected response.')
    all.push(...rows)
    if (rows.length < pageSize) return all
  }

  // Distinguish exactly maxUsers records from a directory that exceeds the cap.
  // Without this one-record probe, an exact 10,000-user directory incorrectly
  // fails even though every user was successfully loaded.
  const overflow = await request(API_ORIGIN, `/api/v1/users?limit=1&offset=${maxUsers}`)
  if (!Array.isArray(overflow)) throw new Error('User directory returned an unexpected response.')
  if (overflow.length === 0) return all
  throw new Error(`User directory exceeded the safe ${maxUsers.toLocaleString()}-user loading limit. Narrow the directory before assigning entitlements.`)
}

export default function AdminMailManagement() {
  const [domains, setDomains] = useState([])
  const [users, setUsers] = useState([])
  const [mailboxes, setMailboxes] = useState([])
  const [selectedDomain, setSelectedDomain] = useState('')
  const [owners, setOwners] = useState({})
  const [freeFlags, setFreeFlags] = useState({})
  const [mailboxOwners, setMailboxOwners] = useState({})
  const [mailboxFreeFlags, setMailboxFreeFlags] = useState({})
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const selected = useMemo(() => domains.find(d => d.id === selectedDomain), [domains, selectedDomain])

  const load = useCallback(async () => {
    setLoading(true); setError(''); setMessage('')
    try {
      const [domainRows, userRows] = await Promise.all([
        request(MAIL_API_ORIGIN, '/api/v1/domains'),
        loadAllUsers(),
      ])
      setDomains(Array.isArray(domainRows) ? domainRows : [])
      setUsers(userRows)
      setOwners(Object.fromEntries((Array.isArray(domainRows) ? domainRows : []).map(d => [d.id, d.owner_user_id || ''])))
      setFreeFlags(Object.fromEntries((Array.isArray(domainRows) ? domainRows : []).map(d => [d.id, Boolean(d.is_free)])))
      const first = selectedDomain || (Array.isArray(domainRows) && domainRows[0]?.id) || ''
      setSelectedDomain(first)
    } catch (e) {
      setError(e.message || 'Unable to load email administration data.')
    } finally { setLoading(false) }
  }, [selectedDomain])

  const loadMailboxes = useCallback(async () => {
    if (!selectedDomain) { setMailboxes([]); return }
    try {
      const rows = await request(MAIL_API_ORIGIN, `/api/v1/mailboxes/${encodeURIComponent(selectedDomain)}`)
      setMailboxes(Array.isArray(rows) ? rows : [])
      setMailboxOwners(Object.fromEntries((Array.isArray(rows) ? rows : []).map(m => [m.id, m.owner_user_id || ''])))
      setMailboxFreeFlags(Object.fromEntries((Array.isArray(rows) ? rows : []).map(m => [m.id, Boolean(m.is_free)])))
    } catch (e) {
      setError(e.message || 'Unable to load mailboxes for this domain.')
    }
  }, [selectedDomain])

  useEffect(() => { void load() }, [load])
  useEffect(() => { void loadMailboxes() }, [loadMailboxes])

  async function saveDomain(domain) {
    setBusy(domain.id); setError(''); setMessage('')
    try {
      const ownerUserId = owners[domain.id] || ''
      if (freeFlags[domain.id] && !ownerUserId) throw new Error('Assign a user before marking a domain as free.')
      await request(MAIL_API_ORIGIN, `/api/v1/domains/${encodeURIComponent(domain.id)}/owner`, {
        method: 'PATCH',
        body: JSON.stringify({ owner_user_id: ownerUserId, is_free: Boolean(freeFlags[domain.id]) }),
      })
      setMessage(`Saved ownership and entitlement for ${domain.name}.`)
      await load()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  async function saveMailbox(mailbox) {
    setBusy(mailbox.id); setError(''); setMessage('')
    try {
      const ownerUserId = mailboxOwners[mailbox.id] || ''
      if (mailboxFreeFlags[mailbox.id] && !ownerUserId) throw new Error('Assign a user before marking a mailbox as free.')
      await request(MAIL_API_ORIGIN, `/api/v1/mailboxes/${encodeURIComponent(mailbox.id)}/owner`, {
        method: 'PATCH',
        body: JSON.stringify({ owner_user_id: ownerUserId, is_free: Boolean(mailboxFreeFlags[mailbox.id]) }),
      })
      setMessage(ownerUserId ? `Assigned ${mailbox.address} to the selected user.` : `Unassigned ${mailbox.address}.`)
      await loadMailboxes()
    } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  return <main style={{ maxWidth: 1120, margin: '0 auto', padding: '32px 16px 80px', color: '#e5e7eb', fontFamily: 'system-ui,sans-serif' }}>
    <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
      <div><h1>Admin · Email & Mailboxes</h1><p style={{ color: '#94a3b8' }}>Assign existing email domains and mailboxes to users. This screen does not create mailboxes or change DNS.</p></div>
      <button type="button" onClick={load} disabled={loading || Boolean(busy)}>{loading ? 'Loading…' : 'Refresh'}</button>
    </header>
    {error && <div role="alert" style={{ ...card, borderColor: '#b91c1c', marginTop: 16 }}>{error}</div>}
    {message && <div role="status" style={{ ...card, borderColor: '#15803d', marginTop: 16 }}>{message}</div>}
    <section style={{ ...card, marginTop: 18 }}>
      <h2>Existing email domains</h2>
      {loading ? <p>Loading domains and users…</p> : domains.length === 0 ? <p>No email domains are registered in the Mail Service database.</p> :
        <div style={{ display: 'grid', gap: 12 }}>
          {domains.map(domain => <div key={domain.id} style={{ borderTop: '1px solid #334155', paddingTop: 12 }}>
            <strong>{domain.name}</strong>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10, marginTop: 10 }}>
              <select aria-label={`Owner for ${domain.name}`} value={owners[domain.id] || ''} onChange={e => setOwners(prev => ({ ...prev, [domain.id]: e.target.value }))} style={{ minWidth: 260, padding: 8 }}>
                <option value="">Unassigned</option>
                {users.map(user => <option key={user.sub || user.id} value={user.sub || user.id}>{user.name || user.email} · {user.email}</option>)}
              </select>
              <label><input type="checkbox" checked={Boolean(freeFlags[domain.id])} onChange={e => setFreeFlags(prev => ({ ...prev, [domain.id]: e.target.checked }))} /> One free email domain</label>
              <button type="button" disabled={Boolean(busy)} onClick={() => saveDomain(domain)}>{busy === domain.id ? 'Saving…' : 'Save assignment'}</button>
              <span style={{ color: '#94a3b8' }}>{domain.active ? 'Provider active' : 'Inactive'} · {domain.is_free ? 'Free' : 'Paid/unassigned entitlement'}</span>
            </div>
          </div>)}
        </div>}
    </section>
    <section style={{ ...card, marginTop: 18 }}>
      <h2>Mailbox assignments</h2>
      <label htmlFor="mail-domain-select">Choose domain</label>
      <select id="mail-domain-select" value={selectedDomain} onChange={e => setSelectedDomain(e.target.value)} style={{ display: 'block', minWidth: 280, maxWidth: '100%', padding: 8, marginTop: 6 }}>
        <option value="">Select a domain</option>
        {domains.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
      </select>
      {selected && <p style={{ color: '#94a3b8' }}>Showing mailboxes for {selected.name}.</p>}
      {mailboxes.length === 0 ? <p style={{ color: '#94a3b8' }}>No mailboxes are currently registered for this domain.</p> :
        mailboxes.map(mailbox => <div key={mailbox.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10, borderTop: '1px solid #334155', padding: '12px 0' }}>
          <div style={{ minWidth: 220, flex: 1 }}><strong>{mailbox.address}</strong><div style={{ color: '#94a3b8', fontSize: 13 }}>{mailbox.active ? 'Active' : 'Inactive'} · {mailbox.quota_mb} MB</div></div>
          <select aria-label={`Owner for ${mailbox.address}`} value={mailboxOwners[mailbox.id] || ''} onChange={e => setMailboxOwners(prev => ({ ...prev, [mailbox.id]: e.target.value }))} style={{ minWidth: 260, padding: 8 }}>
            <option value="">Unassigned</option>
            {users.map(user => <option key={user.sub || user.id} value={user.sub || user.id}>{user.name || user.email} · {user.email}</option>)}
          </select>
          <label><input type="checkbox" checked={Boolean(mailboxFreeFlags[mailbox.id])} onChange={e => setMailboxFreeFlags(prev => ({ ...prev, [mailbox.id]: e.target.checked }))} /> Included free mailbox</label>
          <button type="button" disabled={Boolean(busy)} onClick={() => saveMailbox(mailbox)}>{busy === mailbox.id ? 'Saving…' : 'Assign mailbox'}</button>
        </div>)}
    </section>
  </main>
}
