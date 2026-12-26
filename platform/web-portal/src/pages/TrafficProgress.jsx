import React, { useEffect, useState } from 'react'
import { tryRefresh } from '../lib/tokenRefresh'

const API = 'https://api.shopnoltd.dpdns.org/api/v1/ads/traffic'
const usd = minor => '$' + (minor / 100).toFixed(2)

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
    const timer = window.setInterval(load, 60000)
    return () => window.clearInterval(timer)
  }, [campaign.id])

  async function pay() {
    if (!window.confirm('Pay ' + usd(campaign.budget_minor) + ' from your wallet for up to ' + campaign.budget_minor + ' visits? Delivery speed depends on publisher traffic and is not guaranteed.')) return
    setBusy(true); setError('')
    try { await request('/' + campaign.id + '/pay', 'POST'); await load() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const live = ['approved_for_planning', 'awaiting_supply'].includes(campaign.status)
  const payable = live && campaign.currency === 'USD' && (campaign.requested_channels || []).includes('publisher_network')
  return <div style={{ marginTop: 14 }}>
    {error && <p role="alert" style={{ color: '#b91c1c' }}>{error}</p>}
    {((order === null && payable) || order?.status === 'paying') && <button type="button" onClick={pay} disabled={busy}>{busy ? 'Paying…' : 'Pay from wallet and start'}</button>}
    {order && order.status !== 'paying' && <>
      <strong>{order.status === 'running' && !live ? 'paused' : order.status}: {order.percent}%</strong>
      <progress value={order.delivered} max={order.target} style={{ display: 'block', width: '100%' }} />
      <div>Visits {order.delivered} / {order.target} (remaining {order.remaining})</div>
      <div>Paid {usd(order.paid_minor)} · Used {usd(order.spent_minor)} · Unused {usd(order.paid_minor - order.spent_minor)}</div>
      {order.daily.map(d => <div key={d.day} style={{ color: '#64748b', fontSize: 13 }}>{d.day}: {d.visits} visits</div>)}
    </>}
  </div>
}
