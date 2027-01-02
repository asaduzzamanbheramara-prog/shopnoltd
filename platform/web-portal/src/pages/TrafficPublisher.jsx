import React, { useEffect, useState } from 'react'
import { tryRefresh } from '../lib/tokenRefresh'

const API = 'https://api.shopnoltd.dpdns.org/api/v1/ads'
const card = { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, padding: 20 }
const field = { width: '100%', boxSizing: 'border-box', padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, font: 'inherit', marginTop: 5 }
const button = { padding: '10px 15px', border: 0, borderRadius: 8, background: '#0369a1', color: '#fff', fontWeight: 700, cursor: 'pointer' }

async function request(path, options = {}) {
  const send = token => fetch(API + path, {
    ...options,
    headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: 'Bearer ' + token } : {}) },
  })
  let response = await send(localStorage.getItem('shopno_token') || '')
  if (response.status === 401) {
    const token = await tryRefresh()
    if (token) response = await send(token)
  }
  const raw = await response.text()
  let data = {}
  try { data = raw ? JSON.parse(raw) : {} } catch { data = { detail: raw } }
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed (' + response.status + ')')
  return data
}

export default function TrafficPublisher() {
  const [publisher, setPublisher] = useState(null)
  const [sites, setSites] = useState([])
  const [earnings, setEarnings] = useState([])
  const [displayName, setDisplayName] = useState('')
  const [domain, setDomain] = useState('')
  const [site, setSite] = useState(null)
  const [zone, setZone] = useState({ name: 'Main placement', width: '300', height: '250' })
  const [createdZone, setCreatedZone] = useState(null)
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    request('/publishers/me').then(async profile => {
      setPublisher(profile)
      if (['pending', 'approved'].includes(profile.status)) {
        const siteResult = await request('/publishers/sites')
        setSites(siteResult)
        if (profile.status === 'approved') {
          const earningsResult = await request('/traffic/publishers/earnings')
          setEarnings(earningsResult)
        }
      }
    }).catch(e => {
      if (!(e.message || '').includes('Publisher account not found')) setError(e.message || 'Could not load publisher profile')
    }).finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (publisher?.status !== 'approved') return
    let cancelled = false
    const refreshEarnings = () => request('/traffic/publishers/earnings')
      .then(rows => { if (!cancelled) setEarnings(rows) })
      .catch(() => {})
    const timer = window.setInterval(refreshEarnings, 30000)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [publisher?.status])

  async function run(action) {
    setBusy(true); setError(''); setMessage('')
    try { await action() } catch (e) { setError(e.message || 'Request failed') }
    finally { setBusy(false) }
  }

  function register(e) {
    e.preventDefault()
    return run(async () => {
      const result = await request('/publishers', { method: 'POST', body: JSON.stringify({ display_name: displayName.trim() }) })
      setPublisher(result)
      setMessage('Publisher account created. Register a public website and verify its DNS TXT record to activate earning automatically.')
    })
  }

  function addSite(e) {
    e.preventDefault()
    return run(async () => {
      const result = await request('/publishers/sites', { method: 'POST', body: JSON.stringify({ domain: domain.trim() }) })
      setSite(result)
      setSites(current => [result, ...current.filter(x => x.id !== result.id)])
      setCreatedZone(null)
      setMessage('Add the DNS TXT record below, then verify domain ownership.')
    })
  }

  function verifySite(siteToVerify = site) {
    if (!siteToVerify?.id) return
    return run(async () => {
      const result = await request('/publishers/sites/' + siteToVerify.id + '/verify', { method: 'POST' })
      const updatedSite = { ...siteToVerify, ...result }
      setSite(updatedSite)
      setSites(current => current.map(x => x.id === result.id ? { ...x, ...result } : x))
      if (result.publisher_status) {
        setPublisher(current => current ? { ...current, status: result.publisher_status } : current)
        if (result.publisher_status === 'approved') {
          const rows = await request('/traffic/publishers/earnings')
          setEarnings(rows)
        }
      }
      setMessage('Domain ownership verified. Your publisher account is activated and you can now create an ad placement zone.')
    })
  }

  function addZone(e) {
    e.preventDefault()
    return run(async () => {
      const result = await request('/publishers/sites/' + site.id + '/zones', { method: 'POST', body: JSON.stringify({ name: zone.name.trim(), width: Number(zone.width), height: Number(zone.height) }) })
      setCreatedZone(result)
      setSites(current => current.map(x => x.id === site.id ? { ...x, zones: [...(x.zones || []), result] } : x))
      setMessage('Placement zone created. Copy the publisher tag and add it only to a page where sponsored links are permitted.')
    })
  }

  return <main style={{ maxWidth: 960, margin: '0 auto', padding: '32px 18px 72px', background: '#f8fafc', minHeight: '80vh', color: '#0f172a' }}>
    <header style={{ marginBottom: 22 }}>
      <div style={{ color: '#0369a1', fontWeight: 800, fontSize: 13, letterSpacing: '.08em', textTransform: 'uppercase' }}>Shopnoltd Growth Marketplace</div>
      <h1 style={{ margin: '8px 0' }}>Publisher workspace</h1>
      <p style={{ color: '#475569', lineHeight: 1.7 }}>Register a public website, prove domain ownership with a DNS TXT record, and define placements. Successful DNS verification activates your publisher account automatically; traffic quality and fraud controls continue to apply.</p>
    </header>
    <section role="note" style={{ ...card, borderColor: '#f59e0b', marginBottom: 18 }}>
      <strong>Publisher workspace is OPEN</strong>
      <p style={{ color: '#475569', marginBottom: 0, lineHeight: 1.6 }}>You can register websites, verify domain ownership and create placement zones here. After DNS verification activates your account, add the Shopnoltd tag to a suitable page to opt into approved, funded campaigns. Only consented, signed destination-page loads count as verified visits. Publisher click-throughs, impressions and conversions are tracked separately.</p>
    </section>
    {error && <p role="alert" style={{ color: '#b91c1c' }}>{error}</p>}
    {message && <p role="status" style={{ color: '#166534' }}>{message}</p>}
    {loading ? <p>Loading publisher profile…</p> : !publisher ? <section style={card}>
      <h2>Apply as a publisher</h2>
      <form onSubmit={register}>
        <label>Publisher or business name<input style={field} required minLength={2} maxLength={200} value={displayName} onChange={e => setDisplayName(e.target.value)} /></label>
        <button style={{ ...button, marginTop: 14 }} disabled={busy}>{busy ? 'Submitting…' : 'Submit publisher application'}</button>
      </form>
    </section> : <>
      {publisher.status === 'approved' && <section style={{ ...card, marginBottom: 18 }}>
        <h2 style={{ marginTop: 0 }}>Publisher earnings</h2>
        <p style={{ color: '#475569' }}>Verified, consented landing visits accrue your approved revenue share. Earnings are automatically paid to your Shopnoltd wallet when the balance reaches 5 units in that currency; an administrator can settle smaller balances.</p>
        {earnings.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Currency</th><th style={{ padding: 9 }}>Accrued</th><th style={{ padding: 9 }}>Payout pending</th><th style={{ padding: 9 }}>Settled</th></tr></thead><tbody>{earnings.map(row => <tr key={row.currency}><td style={{ padding: 9 }}>{row.currency}</td><td style={{ padding: 9 }}>{row.accrued}</td><td style={{ padding: 9 }}>{row.pending}</td><td style={{ padding: 9 }}>{row.settled}</td></tr>)}</tbody></table></div> : <p style={{ color: '#64748b' }}>No verified publisher earnings yet.</p>}
      </section>}
      <section style={{ ...card, marginBottom: 18 }}>
        <h2 style={{ marginTop: 0 }}>Publisher status: {publisher.status}</h2>
        <p style={{ color: '#475569' }}>Revenue share: {publisher.revenue_share_bps == null ? 'Set after approval' : (publisher.revenue_share_bps / 100) + '%'}</p>
        {publisher.status !== 'approved' && <p>Register a public website and add the generated DNS TXT record. Successful DNS ownership verification automatically activates your publisher account; no manual queue is needed.</p>}
        <h3>Register a website</h3>
        <form onSubmit={addSite} style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'end' }}>
          <label style={{ flex: '1 1 280px' }}>Website hostname<input style={field} required value={domain} onChange={e => setDomain(e.target.value)} placeholder="example.com" /></label>
          <button style={button} disabled={busy}>Add website</button>
        </form>
      </section>
      {sites.length > 0 && <section style={{ ...card, marginBottom: 18 }}>
        <h2 style={{ marginTop: 0 }}>Your registered inventory</h2>
        <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Website</th><th style={{ padding: 9 }}>Ownership</th><th style={{ padding: 9 }}>Placements and embed tags</th><th style={{ padding: 9 }}>Actions</th></tr></thead><tbody>{sites.map(item => <tr key={item.id}><td style={{ padding: 9 }}>{item.domain}</td><td style={{ padding: 9 }}>{item.verification_status}</td><td style={{ padding: 9 }}>{(item.zones || []).length ? item.zones.map(z => <div key={z.id} style={{ marginBottom: 10 }}><div>{z.name} ({z.width}x{z.height}, {z.status})</div><code style={{ display: 'block', maxWidth: 420, overflowWrap: 'anywhere', fontSize: 11 }}>{'<script async src="https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/tag/' + z.id + '.js"></script>'}</code><button type="button" style={{ ...button, padding: '6px 10px', minHeight: 30, marginTop: 4 }} onClick={() => navigator.clipboard?.writeText('<script async src="https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/tag/' + z.id + '.js"></script>')}>Copy tag</button></div>) : 'No placements yet'}</td><td style={{ padding: 9, whiteSpace: 'nowrap' }}>{item.verification_status !== 'verified' ? <button type="button" style={button} disabled={busy} onClick={() => verifySite(item)}>{busy ? 'Verifying…' : 'Verify DNS'}</button> : <button type="button" style={button} onClick={() => { setSite(item); setCreatedZone(null); setError(''); setMessage('Manage placements for ' + item.domain + '.') }}>Manage placements</button>}</td></tr>)}</tbody></table></div>
      </section>}
      {site && <section style={{ ...card, marginBottom: 18 }}>
        <h2 style={{ marginTop: 0 }}>Domain verification: {site.domain}</h2>
        <p>Status: <strong>{site.verification_status}</strong></p>
        {site.verification_token && <div style={{ background: '#f1f5f9', borderRadius: 8, padding: 14, overflowWrap: 'anywhere' }}>
          <p><strong>DNS record type:</strong> TXT</p>
          <p><strong>Host / Name:</strong> _shopnoltd-verify.{site.domain}</p>
          <p><strong>Value:</strong> {site.verification_token}</p>
        </div>}
        {site.verification_status !== 'verified' && <button style={{ ...button, marginTop: 12 }} disabled={busy} onClick={verifySite}>Verify DNS record</button>}
        {site.verification_status === 'verified' && <>
          <h3>Create an ad placement zone</h3>
          <form onSubmit={addZone} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 12 }}>
            <label>Placement name<input style={field} required value={zone.name} onChange={e => setZone({ ...zone, name: e.target.value })} /></label>
            <label>Width (px)<input style={field} type="number" min="1" max="4096" required value={zone.width} onChange={e => setZone({ ...zone, width: e.target.value })} /></label>
            <label>Height (px)<input style={field} type="number" min="1" max="4096" required value={zone.height} onChange={e => setZone({ ...zone, height: e.target.value })} /></label>
            <button style={{ ...button, alignSelf: 'end' }} disabled={busy}>Create placement</button>
          </form>
        </>}
      </section>}
      {createdZone && <section style={card}>
        <h2 style={{ marginTop: 0 }}>Placement created</h2>
        <p>{createdZone.name} · {createdZone.width} × {createdZone.height}px · {createdZone.status}</p>
        <p style={{ color: '#475569' }}>Place this script in the page body exactly where you consent to display a clearly labelled sponsored link. It selects funded campaigns matching the visitor country with visits remaining.</p>
      <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', background: '#0f172a', color: '#e2e8f0', borderRadius: 8, padding: 14 }}>{'<script async src="https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/tag/' + createdZone.id + '.js"></script>'}</pre>
      <button style={button} onClick={() => navigator.clipboard?.writeText('<script async src="https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/tag/' + createdZone.id + '.js"></script>')}>Copy publisher tag</button>
      </section>}
    </>}
  </main>
}
