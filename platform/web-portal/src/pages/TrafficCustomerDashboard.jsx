import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { tryRefresh } from '../lib/tokenRefresh'

const API = 'https://api.shopnoltd.dpdns.org/api/v1/ads'
const card = { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, padding: 20 }
const button = { display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: '10px 15px', borderRadius: 9, background: '#0369a1', color: '#fff', textDecoration: 'none', fontWeight: 750 }
const secondary = { ...button, background: '#fff', color: '#0f172a', border: '1px solid #cbd5e1' }

async function request(path) {
  const send = token => fetch(API + path, { headers: { Accept: 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}) } })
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

function Status({ value }) {
  const labels = {
    pending_review: 'Pending review',
    approved_for_planning: 'Approved for planning',
    awaiting_supply: 'Awaiting verified supply',
    paused: 'Paused by review',
    rejected: 'Not approved',
  }
  return <span style={{ display: 'inline-flex', borderRadius: 999, padding: '5px 10px', background: '#f1f5f9', color: '#334155', fontSize: 12, fontWeight: 750 }}>{labels[value] || value || 'Unknown'}</span>
}

function money(minor, currency = 'USD') {
  try { return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(minor || 0) / 100) }
  catch { return (Number(minor || 0) / 100).toFixed(2) + ' ' + currency }
}

export default function TrafficCustomerDashboard() {
  const [advertiser, setAdvertiser] = useState(null)
  const [campaigns, setCampaigns] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [profileError, setProfileError] = useState('')
  const [campaignError, setCampaignError] = useState('')

  const refresh = useCallback(async (silent = false) => {
    if (!silent) setRefreshing(true)
    setError('')
    const results = await Promise.allSettled([request('/advertisers/me'), request('/traffic-campaigns')])
    if (results[0].status === 'fulfilled') {
      setAdvertiser(results[0].value)
      setProfileError('')
    } else {
      setAdvertiser(null)
      setProfileError(results[0].reason?.message || 'Advertiser profile unavailable')
    }
    if (results[1].status === 'fulfilled' && Array.isArray(results[1].value)) {
      setCampaigns(results[1].value)
      setCampaignError('')
    } else {
      setCampaigns([])
      setCampaignError(results[1].status === 'rejected' ? (results[1].reason?.message || 'Campaign requests unavailable') : 'Unexpected campaign response format')
    }
    if (results.every(x => x.status === 'rejected')) setError('The traffic workspace could not reach its service. Your other Shopnoltd services are unaffected.')
    setLoading(false)
    setRefreshing(false)
  }, [])

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void refresh(true)
    }, 60000)
    const onVisible = () => { if (document.visibilityState === 'visible') void refresh(true) }
    document.addEventListener('visibilitychange', onVisible)
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible) }
  }, [refresh])

  const pending = campaigns.filter(x => x.status === 'pending_review').length
  const approved = campaigns.filter(x => x.status === 'approved_for_planning').length
  const awaiting = campaigns.filter(x => x.status === 'awaiting_supply').length

  return <main style={{ minHeight: '75vh', background: '#f8fafc', color: '#0f172a', padding: '30px 16px 72px' }}>
    <div style={{ maxWidth: 1120, margin: '0 auto' }}>
      <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 16 }}>
        <div>
          <div style={{ color: '#0369a1', fontWeight: 800, letterSpacing: '.08em', fontSize: 12, textTransform: 'uppercase' }}>Shopnoltd Growth Marketplace</div>
          <h1 style={{ fontSize: 'clamp(30px,5vw,42px)', margin: '8px 0' }}>Traffic campaign dashboard</h1>
          <p style={{ color: '#64748b', marginTop: 0 }}>Your campaign requests, review status and account workspace in one place.</p>
        </div>
        <button type="button" onClick={() => refresh()} disabled={refreshing} style={{ ...secondary, cursor: refreshing ? 'wait' : 'pointer' }}>{refreshing ? 'Refreshing…' : 'Refresh dashboard'}</button>
      </header>

      {error && <div role="alert" style={{ ...card, marginTop: 18, borderColor: '#f59e0b', color: '#92400e' }}>{error} <button type="button" onClick={() => refresh()} style={{ marginLeft: 8 }}>Retry</button></div>}

      <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 14, marginTop: 22 }}>
        {[
          ['Campaign requests', loading ? '…' : campaigns.length, 'All requests linked to this account'],
          ['Pending review', loading ? '…' : pending, 'Awaiting administrator review'],
          ['Approved for planning', loading ? '…' : approved, 'Planning approval only; not live delivery'],
          ['Awaiting supply', loading ? '…' : awaiting, 'Verified publisher supply not yet assigned'],
        ].map(([label, value, note]) => <article key={label} style={card}><div style={{ color: '#64748b', fontSize: 13 }}>{label}</div><div style={{ fontSize: 30, fontWeight: 850, marginTop: 7 }}>{value}</div><div style={{ color: '#64748b', fontSize: 12, marginTop: 5 }}>{note}</div></article>)}
      </section>

      <section style={{ ...card, marginTop: 18 }}>
        <h2 style={{ marginTop: 0 }}>Your advertiser account</h2>
        {loading ? <p>Loading account…</p> : advertiser ? <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
          <div><strong>{advertiser.display_name || 'Advertiser account'}</strong><div style={{ color: '#64748b', marginTop: 5 }}>Account status: {advertiser.status || 'Unknown'}</div></div>
          <Status value={advertiser.status} />
        </div> : <><p>{profileError || 'No advertiser profile is connected to this Shopnoltd account yet.'}</p><Link to="/traffic/manage" style={button}>Open advertiser workspace</Link></>}
        {profileError && advertiser && <p role="status" style={{ color: '#92400e' }}>Account status could not refresh: {profileError}</p>}
      </section>

      <section style={{ marginTop: 22 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <div><h2 style={{ marginBottom: 5 }}>Campaign requests &amp; order history</h2><p style={{ marginTop: 0, color: '#64748b' }}>Every request submitted from your advertiser workspace appears here.</p></div>
          <Link to="/traffic/manage" style={button}>Create campaign request</Link>
        </div>
        {campaignError && <div role="alert" style={{ ...card, color: '#92400e' }}>Campaign history unavailable: {campaignError}</div>}
        {loading ? <div style={card}>Loading campaign history…</div> : !campaignError && campaigns.length === 0 ? <div style={card}><strong>No campaign requests yet.</strong><p style={{ color: '#64748b' }}>Submit a campaign brief to start. You can follow its review status here.</p><Link to="/traffic/manage" style={button}>Start a campaign</Link></div> : <div style={{ display: 'grid', gap: 12 }}>
          {campaigns.map(campaign => <article key={campaign.id} style={card}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 14, flexWrap: 'wrap' }}>
              <div style={{ minWidth: 0, flex: 1 }}>
                <h3 style={{ margin: '0 0 7px', overflowWrap: 'anywhere' }}>{campaign.name}</h3>
                <a href={campaign.destination_url} target="_blank" rel="noopener noreferrer" style={{ color: '#0369a1', overflowWrap: 'anywhere' }}>{campaign.destination_url}</a>
                <div style={{ color: '#64748b', fontSize: 13, marginTop: 9 }}>Created {campaign.created_at ? new Date(campaign.created_at).toLocaleString() : 'date unavailable'}</div>
              </div>
              <Status value={campaign.status} />
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 20, marginTop: 15, color: '#334155', fontSize: 14 }}>
              <span><strong>Requested budget:</strong> {money(campaign.budget_minor, campaign.currency)}</span>
              <span><strong>Objective:</strong> {campaign.objective || '—'}</span>
              <span><strong>Countries:</strong> {(campaign.target_countries || []).join(', ') || 'Not specified'}</span>
            </div>
            {campaign.admin_note && <p style={{ background: '#f8fafc', borderRadius: 8, padding: 10, marginBottom: 0 }}><strong>Review note:</strong> {campaign.admin_note}</p>}
            <p style={{ color: '#64748b', fontSize: 12, marginBottom: 0 }}>Request only — no payment has been collected and no visits are recorded by this dashboard. Delivery remains disabled until operational checks are complete.</p>
          </article>)}
        </div>}
      </section>

      <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 14, marginTop: 22 }}>
        <article style={card}><h3 style={{ marginTop: 0 }}>Publisher workspace</h3><p style={{ color: '#64748b' }}>Apply as a publisher, verify your website domain and manage placement inventory.</p><Link to="/traffic/publish" style={secondary}>Open publisher dashboard</Link></article>
        <article style={card}><h3 style={{ marginTop: 0 }}>Shopnoltd wallet</h3><p style={{ color: '#64748b' }}>Manage your existing Shopnoltd wallet and transactions separately from campaign requests.</p><Link to="/wallet" style={secondary}>Open wallet</Link></article>
        <article style={card}><h3 style={{ marginTop: 0 }}>Help &amp; support</h3><p style={{ color: '#64748b' }}>Contact Shopnoltd support for campaign and account assistance.</p><Link to="/contact" style={secondary}>Contact support</Link></article>
      </section>

      <p style={{ marginTop: 22, color: '#64748b', fontSize: 12 }}>This workspace refreshes while open. It does not stop, pause, close or replace any other Shopnoltd page, service or infrastructure.</p>
    </div>
  </main>
}
