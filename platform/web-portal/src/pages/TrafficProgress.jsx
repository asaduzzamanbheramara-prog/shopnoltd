import React, { useEffect, useState } from 'react'
import { tryRefresh } from '../lib/tokenRefresh'

const API = 'https://api.shopnoltd.dpdns.org/api/v1/ads/traffic'
const money = (minor, currency = 'USD') => { try { return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(minor || 0) / 100) } catch { return (Number(minor || 0) / 100).toFixed(2) + ' ' + currency } }

async function request(path, method = 'GET') {
  const send = token => fetch(API + path, { method, headers: { Authorization: 'Bearer ' + token } })
  let response = await send(localStorage.getItem('shopno_token') || '')
  if (response.status === 401) {
    const token = await tryRefresh()
    if (token) response = await send(token)
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed (' + response.status + ')')
  return data
}

export default function TrafficProgress({ campaign }) {
  const [order, setOrder] = useState(undefined)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const load = () => request('/progress').then(all => { setOrder(all[campaign.id] || null); setError('') }).catch(e => setError(e.message))

  useEffect(() => {
    load()
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') load() }, 15000)
    const onVisible = () => { if (document.visibilityState === 'visible') load() }
    document.addEventListener('visibilitychange', onVisible)
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible) }
  }, [campaign.id])

  async function pay() {
    if (!window.confirm('Pay ' + money(campaign.budget_minor, campaign.currency) + ' from your ' + campaign.currency + ' wallet for up to ' + (campaign.requested_visits || campaign.budget_minor).toLocaleString() + ' consented, verified destination-page visits? Only visits confirmed by the first-party landing beacon count. Delivery speed depends on eligible publisher supply and visitor consent.')) return
    setBusy(true); setError('')
    try { await request('/' + campaign.id + '/pay', 'POST'); await load() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  async function cancel() {
    const remaining = money(order?.remaining_minor, order?.currency || campaign.currency)
    if (!window.confirm('Stop this campaign and refund its unused prepaid balance (' + remaining + ') to your Shopnoltd wallet? Verified visits already delivered remain billable.')) return
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await request('/' + campaign.id + '/cancel', 'POST')
      setNotice('Campaign cancelled. Refunded ' + money(result.refunded_minor, result.currency) + ' to your Shopnoltd wallet.')
      await load()
    } catch (e) { setError(e.message || 'Could not cancel campaign or reconcile refund') }
    finally { setBusy(false) }
  }

  const live = ['approved_for_planning', 'awaiting_supply'].includes(campaign.status)
  const payable = live && (campaign.requested_channels || []).length === 1 && campaign.requested_channels[0] === 'publisher_network'
  return <div style={{ marginTop: 14 }}>
    {notice && <p role="status" style={{ color: '#166534' }}>{notice}</p>}
    {error && <p role="alert" style={{ color: '#b91c1c' }}>{error} {error.toLowerCase().includes('wallet balance') && <a href="/wallet" style={{ color: '#0369a1', fontWeight: 700 }}>Add balance</a>}</p>}
    {campaign.objective === 'website_visits' && !order && <p role="status" style={{ background: '#eff6ff', border: '1px solid #93c5fd', borderRadius: 8, padding: 12, color: '#1e40af' }}>Before funding, the system checks recent verified publisher supply for every target country. Each selected country needs 20 publisher ad-tag requests from at least 3 verified sites across 3 days; worldwide campaigns need 100 requests across the same minimum coverage. Your wallet is charged only after you confirm Pay and the payment service accepts it.</p>}
    {((order === null && payable) || order?.status === 'paying') && <button type="button" onClick={pay} disabled={busy}>{busy ? 'Paying…' : 'Pay from wallet and start'}</button>}
    {order === null && campaign.objective === 'website_visits' && <section aria-label="Campaign visitor progress" style={{ marginTop: 12, padding: 14, border: '1px solid #cbd5e1', borderRadius: 10, background: '#fff' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}><strong>Awaiting verified publisher supply</strong><span style={{ color: '#64748b', fontSize: 13 }}>0% complete</span></div>
      <progress value={0} max={Math.max(1, Number(campaign.requested_visits || 0))} style={{ display: 'block', width: '100%', height: 12, margin: '9px 0' }} />
      <div><strong>Verified destination-page visits:</strong> 0 / {Number(campaign.requested_visits || 0).toLocaleString()} | {Number(campaign.requested_visits || 0).toLocaleString()} remaining</div>
      <small style={{ display: 'block', color: '#64748b', marginTop: 6 }}>Campaign funding becomes available after recent publisher supply is verified for the selected audience. The live meter counts only consented, signed destination-page loads.</small>
    </section>}
    {order && order.status !== 'paying' && <>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}><strong>{order.status === 'running' && !live ? 'Paused by campaign review' : order.status.replaceAll('_', ' ')} | {order.percent}%</strong><span style={{ color: '#64748b', fontSize: 13 }}>Auto-refreshes every 15 seconds</span></div>
      <progress value={order.delivered} max={order.target} style={{ display: 'block', width: '100%', height: 12, margin: '9px 0' }} />
      <div><strong>Verified destination-page visits:</strong> {Number(order.verified_visits ?? order.delivered).toLocaleString()} / {Number(order.target).toLocaleString()} | {Number(order.remaining).toLocaleString()} remaining</div>
      <div style={{ color: '#64748b', fontSize: 13, marginTop: 5 }}>Unique publisher click-throughs: {Number(order.unique_click_throughs || 0).toLocaleString()} · Only consented, signed landing-page loads count toward completion.</div>
      <div style={{ color: '#475569', fontSize: 13, marginTop: 5 }}>Publisher share accrued: {Number(order.publisher_accrued || 0).toFixed(6)} {order.currency} · pending payout: {Number(order.publisher_pending || 0).toFixed(6)} · settled: {Number(order.publisher_settled || 0).toFixed(6)}</div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14, marginTop: 8, color: '#334155' }}><span>Paid: {money(order.paid_minor, order.currency)}</span><span>Metered allocation: {money(order.spent_minor, order.currency)}</span><span>Prepaid not yet metered: {money(order.remaining_minor, order.currency)}</span>{Number(order.refunded_minor || 0) > 0 && <span>Refunded: {money(order.refunded_minor, order.currency)}</span>}</div>
      <small style={{ display: 'block', color: '#64748b', marginTop: 8 }}>The campaign budget is charged upfront. Metering allocates spend to unique, consented destination-page visits confirmed by a signed first-party beacon. Publisher clicks are reported separately and do not count as visits. Cancel a running or paused campaign to stop delivery and automatically credit its unused prepaid balance back to your wallet. Refund requests use a stable idempotency key, so retrying after a network timeout cannot double-credit.</small>
      {['running', 'paused'].includes(order.status) && <button type="button" onClick={cancel} disabled={busy} style={{ marginTop: 12, padding: '9px 14px', border: '1px solid #dc2626', borderRadius: 8, background: '#fff', color: '#b91c1c', fontWeight: 700 }}>{busy ? 'Processing…' : 'Stop campaign and refund unused balance'}</button>}
      {order.daily.map(d => <div key={d.day} style={{ color: '#64748b', fontSize: 13 }}>{d.day}: {d.visits} verified landing visits</div>)}
    </>}
  </div>
}
