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
  const load = () => request('/progress').then(all => { setOrder(all[campaign.id] || null); setError('') }).catch(e => setError(e.message))

  useEffect(() => {
    load()
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') load() }, 15000)
    const onVisible = () => { if (document.visibilityState === 'visible') load() }
    document.addEventListener('visibilitychange', onVisible)
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible) }
  }, [campaign.id])

  async function pay() {
    if (!window.confirm('Pay ' + money(campaign.budget_minor, campaign.currency) + ' from your ' + campaign.currency + ' wallet for up to ' + (campaign.requested_visits || campaign.budget_minor).toLocaleString() + ' qualified outbound visits? Delivery speed depends on eligible publisher traffic and is not guaranteed.')) return
    setBusy(true); setError('')
    try { await request('/' + campaign.id + '/pay', 'POST'); await load() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const live = ['approved_for_planning', 'awaiting_supply'].includes(campaign.status)
  const payable = live && (campaign.requested_channels || []).length === 1 && campaign.requested_channels[0] === 'publisher_network'
  return <div style={{ marginTop: 14 }}>
    {error && <p role="alert" style={{ color: '#b91c1c' }}>{error} {error.toLowerCase().includes('wallet balance') && <a href="/wallet" style={{ color: '#0369a1', fontWeight: 700 }}>Add balance</a>}</p>}
    {campaign.objective === 'website_visits' && !order && <p role="status" style={{ background: '#fff7ed', border: '1px solid #fdba74', borderRadius: 8, padding: 12, color: '#9a3412' }}>Not ready to fund: the current publisher meter verifies outbound clicks, not visits on your destination website. Wallet payment is blocked until destination-side visit verification is integrated.</p>}
    {((order === null && payable && campaign.objective !== 'website_visits') || order?.status === 'paying') && <button type="button" onClick={pay} disabled={busy}>{busy ? 'Paying…' : 'Pay from wallet and start'}</button>}
    {order && order.status !== 'paying' && <>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}><strong>{order.status === 'running' && !live ? 'Paused by campaign review' : order.status.replaceAll('_', ' ')} | {order.percent}%</strong><span style={{ color: '#64748b', fontSize: 13 }}>Auto-refreshes every 15 seconds</span></div>
      <progress value={order.delivered} max={order.target} style={{ display: 'block', width: '100%', height: 12, margin: '9px 0' }} />
      <div><strong>Verified outbound clicks (not destination-page visits):</strong> {Number(order.delivered).toLocaleString()} / {Number(order.target).toLocaleString()} | {Number(order.remaining).toLocaleString()} remaining</div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14, marginTop: 8, color: '#334155' }}><span>Paid: {money(order.paid_minor, order.currency)}</span><span>Metered allocation: {money(order.spent_minor, order.currency)}</span><span>Prepaid not yet metered: {money(order.remaining_minor, order.currency)}</span></div>
      <small style={{ display: 'block', color: '#64748b', marginTop: 8 }}>The full campaign budget is charged upfront. Metering allocates prepaid spend to unique verified outbound click-throughs; the remaining prepaid amount is not automatically refunded in this release. A click-through does not guarantee that the destination page fully loads or converts.</small>
      {order.daily.map(d => <div key={d.day} style={{ color: '#64748b', fontSize: 13 }}>{d.day}: {d.visits} verified outbound clicks</div>)}
    </>}
  </div>
}
