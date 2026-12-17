import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { platformApi } from '../lib/platformApi'

const panel = { border: '1px solid #e2e8f0', borderRadius: 12, padding: 16, background: '#fff', minWidth: 0 }
const muted = { color: '#64748b' }
function rowsOf(result) { return result?.report?.rows || [] }
function dimension(row, index = 0) { return row?.dimensionValues?.[index]?.value || row?.keys?.[index] || '(not set)' }
function metric(row, index) { return row?.metricValues?.[index]?.value || '0' }
function fmt(value) {
  const number = Number(value)
  return Number.isFinite(number) ? new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(number) : value || '—'
}
function Metric({ label, value }) {
  return <div style={panel}><div style={muted}>{label}</div><div style={{ fontSize: 28, fontWeight: 750, marginTop: 6 }}>{fmt(value)}</div></div>
}
function DataTable({ title, headings, rows, empty }) {
  return <section style={panel}><h2 style={{ margin: '0 0 12px', fontSize: 18 }}>{title}</h2>
    {rows.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
      <thead><tr>{headings.map(h => <th key={h} style={{ textAlign: 'left', padding: 8, borderBottom: '1px solid #e2e8f0' }}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j} style={{ padding: 8, borderBottom: '1px solid #f1f5f9', overflowWrap: 'anywhere' }}>{cell}</td>)}</tr>)}</tbody>
    </table></div> : <p style={muted}>{empty || 'No report rows available for this period.'}</p>}
  </section>
}
export default function AdminGoogleAnalytics() {
  const [connections, setConnections] = useState([])
  const [connectionsLoaded, setConnectionsLoaded] = useState(false)
  const [ga4Id, setGa4Id] = useState('')
  const [gscId, setGscId] = useState('')
  const [days, setDays] = useState('28')
  const [ga4, setGa4] = useState(null)
  const [gsc, setGsc] = useState(null)
  const [loading, setLoading] = useState(false)
  const [connectionError, setConnectionError] = useState('')
  const [ga4Error, setGa4Error] = useState('')
  const [gscError, setGscError] = useState('')
  const ga4Connections = useMemo(() => connections.filter(x => x.platform === 'ga4' && x.status === 'connected'), [connections])
  const gscConnections = useMemo(() => connections.filter(x => x.platform === 'search-console' && x.status === 'connected'), [connections])

  useEffect(() => {
    platformApi.omnichannelConnections().then(items => {
      const list = Array.isArray(items) ? items : []
      setConnections(list)
      setConnectionsLoaded(true)
      const ga = list.find(x => x.platform === 'ga4' && x.status === 'connected')
      const sc = list.find(x => x.platform === 'search-console' && x.status === 'connected')
      if (ga) setGa4Id(String(ga.platform_account_id))
      if (sc) setGscId(String(sc.platform_account_id))
    }).catch(error => setConnectionError(error.message || 'Could not load connected Google properties.'))
  }, [])

  const loadReports = useCallback(async () => {
    setLoading(true)
    setGa4Error('')
    setGscError('')
    const end = new Date()
    end.setUTCDate(end.getUTCDate() - 1)
    const start = new Date(end)
    start.setUTCDate(start.getUTCDate() - Number(days) + 1)
    const dateParams = { start_date: start.toISOString().slice(0, 10), end_date: end.toISOString().slice(0, 10) }
    const tasks = []
    if (ga4Id) tasks.push(platformApi.googleAnalyticsReport({
      ...dateParams, account_id: ga4Id, dimensions: 'date',
      metrics: 'sessions,activeUsers,newUsers,screenPageViews,eventCount', limit: '100',
    }).then(setGa4).catch(error => { setGa4(null); setGa4Error(error.message || 'GA4 report failed.') }))
    else { setGa4(null); setGa4Error('Connect a Google Analytics 4 property in Platform Accounts first.') }
    if (gscId) tasks.push(platformApi.googleSearchConsoleReport({
      ...dateParams, account_id: gscId, dimensions: 'query', search_type: 'web', limit: '100',
    }).then(setGsc).catch(error => { setGsc(null); setGscError(error.message || 'Search Console report failed.') }))
    else { setGsc(null); setGscError('Connect a Search Console property in Platform Accounts first.') }
    await Promise.all(tasks)
    setLoading(false)
  }, [days, ga4Id, gscId])
  useEffect(() => { if (connectionsLoaded) loadReports() }, [connectionsLoaded, loadReports])

  const gaRows = rowsOf(ga4)
  const scRows = rowsOf(gsc)
  const totals = ga4?.report?.totals?.[0]?.metricValues || []
  const summary = ga4 ? [
    ['Sessions', totals[0]?.value ?? '—'], ['Active users', totals[1]?.value ?? '—'],
    ['New users', totals[2]?.value ?? '—'], ['Page views', totals[3]?.value ?? '—'],
    ['Events', totals[4]?.value ?? '—'],
  ] : []

  return <main style={{ maxWidth: 1280, margin: '0 auto', padding: '28px 20px 72px', color: '#0f172a' }}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', gap: 12, flexWrap: 'wrap' }}>
      <div><h1 style={{ margin: 0 }}>Google Analytics & Search Console</h1>
        <p style={muted}>Read-only traffic and organic-search reporting from Google. These metrics are not proof of purchases or verified human visits.</p></div>
      <Link to="/admin/analytics">First-party visitor analytics</Link>
    </div>
    <section style={{ ...panel, margin: '18px 0', display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(210px,1fr))', gap: 12 }}>
      <label>Reporting period<select value={days} onChange={e => setDays(e.target.value)} style={{ display: 'block', width: '100%', padding: 9, marginTop: 5 }}><option value="7">Last 7 complete days</option><option value="28">Last 28 complete days</option><option value="90">Last 90 complete days</option></select></label>
      <label>GA4 property<select value={ga4Id} onChange={e => setGa4Id(e.target.value)} style={{ display: 'block', width: '100%', padding: 9, marginTop: 5 }}><option value="">Select connected property</option>{ga4Connections.map(x => <option key={x.id} value={x.platform_account_id}>{x.display_name || x.platform_account_id}</option>)}</select></label>
      <label>Search Console site<select value={gscId} onChange={e => setGscId(e.target.value)} style={{ display: 'block', width: '100%', padding: 9, marginTop: 5 }}><option value="">Select connected property</option>{gscConnections.map(x => <option key={x.id} value={x.platform_account_id}>{x.display_name || x.platform_account_id}</option>)}</select></label>
      <div style={{ display: 'flex', alignItems: 'end' }}><button type="button" disabled={loading} onClick={loadReports} style={{ padding: '10px 14px', borderRadius: 8, border: 0, background: '#0f172a', color: '#fff', cursor: 'pointer', width: '100%' }}>{loading ? 'Loading…' : 'Refresh reports'}</button></div>
    </section>
    {connectionError && <p role="alert" style={{ color: '#b91c1c' }}>{connectionError}</p>}
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 12, marginBottom: 16 }}>
      {summary.map(([label, value]) => <Metric key={label} label={label} value={value} />)}
    </div>
    {ga4Error && <p role="alert" style={{ color: '#b91c1c' }}>GA4: {ga4Error} <Link to="/connections/platform-accounts">Connect a property</Link></p>}
    {gscError && <p role="alert" style={{ color: '#b91c1c' }}>Search Console: {gscError} <Link to="/connections/platform-accounts">Connect a property</Link></p>}
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(320px,1fr))', gap: 14 }}>
      <DataTable title="GA4 daily activity" headings={['Date', 'Sessions', 'Active users', 'New users', 'Page views', 'Events']}
        rows={gaRows.map(row => [dimension(row), ...[0, 1, 2, 3, 4].map(i => fmt(metric(row, i)))])}
        empty="No GA4 data for this period, or the selected property has no available rows." />
      <DataTable title="Top Search Console queries" headings={['Search query', 'Clicks', 'Impressions', 'CTR', 'Position']}
        rows={scRows.slice(0, 25).map(row => [dimension(row), fmt(row.clicks), fmt(row.impressions), (Number(row.ctr || 0) * 100).toFixed(2) + '%', fmt(row.position)])}
        empty="No Search Console query data for this period. Google may delay recent data." />
    </div>
    <p style={{ ...muted, fontSize: 12, marginTop: 16 }}>Google data is fetched on demand using read-only OAuth scopes. Only complete days are requested; Google reporting delays and API quotas may affect results. No tracking traffic, clicks, impressions, or ad interactions are generated.</p>
  </main>
}
