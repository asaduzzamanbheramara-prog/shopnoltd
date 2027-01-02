import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { tryRefresh } from '../lib/tokenRefresh'
import { isPlatformAdmin } from '../lib/jwt'
import CountryPicker from '../components/CountryPicker'
import { createCheckout, getPaymentGateways, getWallet } from '../lib/financialApi'

const API = 'https://api.shopnoltd.dpdns.org/api/v1/ads'
const CHANNELS = [
  ['publisher_network', 'Verified publisher websites'],
  ['search_ads', 'Search advertising'],
  ['social_ads', 'Social advertising'],
  ['creator_partnerships', 'Creator partnerships'],
  ['newsletter', 'Permission-based newsletters'],
]
const card = { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 16, padding: 'clamp(16px,3vw,28px)' }
const field = { width: '100%', boxSizing: 'border-box', padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, font: 'inherit', marginTop: 5 }
const button = { padding: '12px 18px', minHeight: 44, border: 0, borderRadius: 8, background: '#0369a1', color: '#fff', fontWeight: 700, cursor: 'pointer' }

async function request(path, options = {}) {
  const once = accessToken => fetch(API + path, {
    signal: AbortSignal.timeout(60000),
    ...options,
    headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(accessToken ? { Authorization: 'Bearer ' + accessToken } : {}) },
  })
  const send = async token => {
    try { return await once(token) }
    catch {
      if (!options.method) { try { return await once(token) } catch {} }
      throw new Error(options.method ? 'No response from the server. Refresh and check your requests before trying again.' : 'Cannot reach the server. Check your connection and reload.')
    }
  }
  let response = await send(localStorage.getItem('shopno_token') || '')
  if (response.status === 401) {
    const refreshed = await tryRefresh()
    if (refreshed) response = await send(refreshed)
  }
  const raw = await response.text()
  let body = {}
  try { body = raw ? JSON.parse(raw) : {} } catch { body = { detail: raw } }
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Request failed (' + response.status + ')')
  return body
}

const DRAFT = 'shopnoltd_traffic_draft'
function withDraft(defaults) {
  try { return { ...defaults, ...JSON.parse(localStorage.getItem(DRAFT) || '{}') } }
  catch { return defaults }
}

const STEPS = ['Submitted', 'In review', 'Approved']
function Progress({ status }) {
  if (status === 'rejected') return <span style={{ color: '#b91c1c', fontWeight: 700 }}>Rejected</span>
  const done = { pending_review: 2, approved_for_planning: 3, awaiting_supply: 3 }[status]
  const label = status.replaceAll('_', ' ')
  if (!done) return <span>{label}</span>
  return <div style={{ minWidth: 150 }}>
    <div aria-hidden="true" style={{ display: 'flex', gap: 3 }}>{STEPS.map((x, i) => <span key={x} style={{ flex: 1, height: 6, borderRadius: 3, background: i < done ? '#0369a1' : '#e2e8f0' }} />)}</div>
    <small>{label}</small>
  </div>
}

function money(minor, currency) {
  try { return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(minor) / 100) }
  catch { return (Number(minor) / 100).toFixed(2) + ' ' + currency }
}


function WalletTopUp({ currency }) {
  const [wallet, setWallet] = useState(null)
  const [gateways, setGateways] = useState([])
  const [gateway, setGateway] = useState('')
  const [amount, setAmount] = useState('25')
  const [phone, setPhone] = useState('')
  const [loading, setLoading] = useState(true)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    Promise.all([getWallet(currency), getPaymentGateways()])
      .then(([balance, paymentData]) => {
        if (cancelled) return
        setWallet(balance)
        setGateways((paymentData?.gateways || []).filter(g => g.enabled === true && g.available === true))
      })
      .catch(e => { if (!cancelled) setError(e.message || 'Could not load wallet balance and payment gateways') })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [currency])

  const compatible = gateways.filter(g =>
    !g.currencies?.length || g.currencies.map(x => String(x).toUpperCase()).includes(currency)
  )

  useEffect(() => {
    if (!compatible.length) { setGateway(''); return }
    const preferred = currency === 'BDT'
      ? compatible.find(g => g.name === 'moneybag') || compatible[0]
      : compatible.find(g => g.name === gateway) || compatible.find(g => g.name === 'stripe') || compatible[0]
    if (preferred && preferred.name !== gateway) setGateway(preferred.name)
  }, [currency, gateways, gateway])

  async function addBalance(e) {
    e.preventDefault()
    const value = Number(amount)
    if (!Number.isFinite(value) || value <= 0) {
      setError('Enter an amount greater than zero.')
      return
    }
    if (!gateway || !compatible.some(g => g.name === gateway)) {
      setError('No live payment gateway supports this wallet currency right now.')
      return
    }
    if (gateway === 'moneybag' && currency === 'BDT' && !/^01[3-9]\d{8}$/.test(phone.replace(/\s+/g, ''))) {
      setError('Enter a valid Bangladesh mobile number for the hosted checkout.')
      return
    }
    setWorking(true)
    setError('')
    setMessage('')
    try {
      const checkout = await createCheckout({
        gateway,
        amount: value,
        currency,
        reference: 'traffic-wallet-topup-' + crypto.randomUUID(),
        customer_phone: phone || undefined,
      })
      const redirect = checkout?.redirect_url || checkout?.checkout_url
      if (redirect) {
        window.location.assign(redirect)
        return
      }
      setMessage(checkout?.note || 'Payment request created. Check its status in Transactions.')
    } catch (e) {
      setError(e.message || 'Could not create wallet top-up checkout')
    } finally {
      setWorking(false)
    }
  }

  return (
    <section style={{ ...card, marginBottom: 18, borderColor: '#7dd3fc' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div>
          <h2 style={{ margin: '0 0 5px' }}>Shopnoltd wallet balance</h2>
          <small style={{ color: '#64748b' }}>Campaign funding uses the wallet for the selected currency. No automatic currency conversion.</small>
        </div>
        <Link to="/wallet" style={{ color: '#0369a1', fontWeight: 750 }}>Full wallet & ledger</Link>
      </div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, margin: '14px 0' }}>
        <strong style={{ fontSize: 30 }}>{loading ? '…' : (wallet?.balance ?? '—')}</strong>
        <span style={{ color: '#64748b', fontWeight: 700 }}>{wallet?.currency || currency}</span>
        {wallet?.frozen != null && <small style={{ color: '#64748b' }}>· Frozen: {wallet.frozen}</small>}
      </div>
      {error && <p role="alert" style={{ color: '#b91c1c' }}>{error}</p>}
      {message && <p role="status" style={{ color: '#166534' }}>{message}</p>}
      <form onSubmit={addBalance} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(170px,1fr))', gap: 12, alignItems: 'end' }}>
        <label>Amount ({currency})
          <input style={field} type="number" min="0.01" step="0.01" required value={amount} onChange={e => setAmount(e.target.value)} />
        </label>
        <label>Payment method
          <select style={field} value={gateway} onChange={e => setGateway(e.target.value)} disabled={loading || !compatible.length} required>
            {compatible.map(g => <option key={g.name} value={g.name}>{g.display_name || g.name}</option>)}
          </select>
        </label>
        {currency === 'BDT' && gateway === 'moneybag' && <label>Mobile number
          <input style={field} type="tel" inputMode="tel" placeholder="01XXXXXXXXX" value={phone} onChange={e => setPhone(e.target.value)} required />
        </label>}
        <button type="submit" style={button} disabled={loading || working || !compatible.length}>
          {working ? 'Preparing secure checkout…' : 'Add balance securely'}
        </button>
      </form>
      {!loading && !compatible.length && <p style={{ color: '#92400e', marginBottom: 0 }}>No live online gateway currently supports {currency}. You can still view your wallet and transactions.</p>}
      <small style={{ display: 'block', color: '#64748b', marginTop: 10 }}>Your wallet is credited only after the payment provider confirms a successful payment. Creating a checkout does not add funds by itself.</small>
    </section>
  )
}

export default function TrafficCampaigns() {
  const [advertiser, setAdvertiser] = useState(null)
  const [advertiserName, setAdvertiserName] = useState('')
  const [campaigns, setCampaigns] = useState([])
  const [adminCampaigns, setAdminCampaigns] = useState([])
  const [adminAdvertisers, setAdminAdvertisers] = useState([])
  const [adminPublishers, setAdminPublishers] = useState([])
  const [adminInventory, setAdminInventory] = useState([])
  const [adminRevenue, setAdminRevenue] = useState([])
  const [candidateResults, setCandidateResults] = useState({})
  const admin = isPlatformAdmin()
  const [form, setForm] = useState(() => withDraft({ name: '', destination_url: '', description: '', objective: 'website_visits', requested_channels: ['publisher_network'], target_countries: 'US', budget: '25', requested_visits: '2500', currency: 'USD', utm_source: 'shopnoltd', utm_medium: 'referral', utm_campaign: '' }))
  useEffect(() => { try { localStorage.setItem(DRAFT, JSON.stringify(form)) } catch {} }, [form])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  async function refreshAdminQueues() {
    if (!admin) return
    const results = await Promise.allSettled([
      request('/admin/advertisers'),
      request('/admin/publishers'),
      request('/traffic-campaigns/admin'),
      request('/admin/inventory'),
      request('/traffic/admin/platform-earnings'),
    ])
    if (results[0].status === 'fulfilled') setAdminAdvertisers(results[0].value)
    if (results[1].status === 'fulfilled') setAdminPublishers(results[1].value)
    if (results[2].status === 'fulfilled') setAdminCampaigns(results[2].value)
    if (results[3].status === 'fulfilled') setAdminInventory(results[3].value)
    if (results[4].status === 'fulfilled') setAdminRevenue(results[4].value)
    const failed = results.find(x => x.status === 'rejected')
    if (failed) setError(failed.reason?.message || 'One or more review queues could not be loaded')
  }

  async function approveAccount(kind, id) {
    setBusy(true); setError(''); setMessage('')
    try {
      await request('/admin/' + kind + '/' + id + '/approve', { method: 'POST' })
      setMessage(kind === 'advertisers' ? 'Advertiser approved. Campaign intake is now available to this account.' : 'Publisher approved. Website inventory registration is now available.')
      await refresh()
    } catch (e) { setError(e.message || 'Could not approve account') }
    finally { setBusy(false) }
  }

  async function refresh() {
    setLoading(true); setError('')
    try {
      const a = await request('/advertisers/me')
      setAdvertiser(a)
      setCampaigns(await request('/traffic-campaigns'))
      if (admin) await refreshAdminQueues()
    } catch (e) {
      if ((e.message || '').includes('Advertiser account not found')) {
        setAdvertiser(null)
        setCampaigns([])
        if (admin) await refreshAdminQueues()
      } else setError(e.message || 'Could not load campaign workspace')
    } finally { setLoading(false) }
  }
  useEffect(() => { refresh() }, [])

  async function register(e) {
    e.preventDefault()
    setBusy(true); setError(''); setMessage('')
    try {
      const a = await request('/advertisers', { method: 'POST', body: JSON.stringify({ display_name: advertiserName.trim() }) })
      setAdvertiser(a)
      setMessage('Advertiser account created. You can submit a campaign brief now; each campaign still requires its own approval before payment and delivery.')
    } catch (e) { setError(e.message || 'Could not submit advertiser application') }
    finally { setBusy(false) }
  }

  async function loadPublisherCandidates(id) {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await request('/traffic-campaigns/admin/' + id + '/publisher-candidates')
      setCandidateResults(current => ({ ...current, [id]: result }))
      setMessage(result.notice || 'Publisher candidate review loaded.')
    } catch (e) { setError(e.message || 'Could not load publisher candidates') }
    finally { setBusy(false) }
  }

  async function settlePublisherEarnings() {
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await request('/traffic/admin/publisher-payouts/settle', { method: 'POST' })
      const settled = (result.payouts || []).filter(x => x.status === 'settled').length
      const pending = (result.payouts || []).filter(x => x.status === 'pending').length
      setMessage('Publisher payout batches processed: ' + settled + ' settled, ' + pending + ' still pending. Safe to retry; wallet credits are idempotent.')
    } catch (e) { setError(e.message || 'Could not settle publisher earnings') }
    finally { setBusy(false) }
  }

  async function reviewCampaign(id, status) {
    setBusy(true); setError(''); setMessage('')
    try {
      await request('/traffic-campaigns/admin/' + id, { method: 'PATCH', body: JSON.stringify({ status, admin_note: status === 'approved_for_planning' ? 'Approved. Delivery starts only after wallet payment.' : '' }) })
      setMessage('Campaign review status updated.')
      await refresh()
    } catch (e) { setError(e.message || 'Could not update campaign review') }
    finally { setBusy(false) }
  }

  function toggleChannel(value) {
    setForm(current => ({ ...current, requested_channels: current.requested_channels.includes(value)
      ? current.requested_channels.filter(x => x !== value) : [...current.requested_channels, value] }))
  }

  async function submit(e) {
    e.preventDefault(); setBusy(true); setError(''); setMessage('')
    try {
      const amount = Number(form.budget)
      const visits = Number(form.requested_visits)
      const budgetMinor = Math.round(amount * 100)
      if (!Number.isFinite(amount) || amount < 10) throw new Error('Minimum requested campaign budget is 10 units of the selected currency.')
      if (!Number.isSafeInteger(visits) || visits < 1 || visits > budgetMinor || budgetMinor % visits !== 0) throw new Error('Choose a whole-number visit target that divides the budget evenly.')
      if (!form.requested_channels.length) throw new Error('Choose at least one promotion channel.')
      const tagged = Boolean(form.utm_source.trim() && form.utm_medium.trim())
      let destination
      try { destination = new URL(form.destination_url.trim()) } catch { throw new Error('Enter a full website address, such as https://example.com') }
      if (destination.protocol !== 'https:') throw new Error('The destination website must start with https://')
      const campaignTag = form.utm_campaign.trim() || form.name.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
      if (tagged) destination.searchParams.set('utm_source', form.utm_source.trim())
      if (tagged) destination.searchParams.set('utm_medium', form.utm_medium.trim())
      if (tagged) destination.searchParams.set('utm_campaign', campaignTag)
      const result = await request('/traffic-campaigns', { method: 'POST', body: JSON.stringify({
        name: form.name.trim(), destination_url: destination.toString(), description: form.description.trim(),
        objective: form.objective, requested_channels: form.requested_channels,
        target_countries: form.target_countries.split(',').map(x => x.trim().toUpperCase()).filter(Boolean),
        budget_minor: budgetMinor, requested_visits: visits, currency: form.currency,
      }) })
      setMessage(result.notice || 'Campaign request submitted for review.')
      setForm(current => ({ ...current, name: '', destination_url: '', description: '' }))
      await refresh()
    } catch (e) { setError(e.message || 'Could not submit campaign') }
    finally { setBusy(false) }
  }

  return <main style={{ maxWidth: 1120, margin: '0 auto', padding: '32px 18px 72px', background: '#f8fafc', minHeight: '80vh', color: '#0f172a' }}>
    <header style={{ marginBottom: 22 }}>
      <div style={{ color: '#0369a1', fontWeight: 800, fontSize: 13, letterSpacing: '.08em', textTransform: 'uppercase' }}>Shopnoltd Growth Marketplace</div>
      <h1 style={{ margin: '8px 0', fontSize: 'clamp(28px,4vw,40px)' }}>Website traffic & promotion</h1>
      <p style={{ color: '#475569', lineHeight: 1.7, maxWidth: 850 }}>Submit a website promotion brief, choose eligible marketing channels and target countries, and track its review status. Publisher-only campaigns targeting Shopnoltd or a domain you have verified are approved automatically; other destinations and channels require review before delivery.</p>
    </header>
    <section role="note" style={{ ...card, borderColor: '#f59e0b', marginBottom: 18 }}>
      <strong>Transparent delivery policy</strong>
      <p style={{ marginBottom: 0, color: '#475569', lineHeight: 1.6 }}>Submitting a brief does not buy or guarantee visits. Approved publisher-website campaigns can be paid from your matching-currency Shopnoltd wallet on the traffic dashboard. Only consented destination-page loads confirmed by a signed first-party beacon count toward the visit target; publisher clicks are reported separately. No bots, forced clicks, hidden frames or fabricated engagement.</p>
    </section>
    <section style={{ ...card, marginBottom: 18 }}>
      <h2 style={{ marginTop: 0 }}>Destination-page measurement setup</h2>
      <p style={{ color: '#475569', lineHeight: 1.6 }}>For an external destination website, install this beacon on the destination pages. It records a visit only after the visitor explicitly opts into advertising measurement. Shopnoltd destination pages already include the beacon.</p>
      <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', background: '#0f172a', color: '#e2e8f0', borderRadius: 8, padding: 14 }}>{'<script async src="https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/beacon.js"></script>'}</pre>
      <button type="button" style={button} onClick={() => navigator.clipboard?.writeText('<script async src="https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/beacon.js"></script>')}>Copy destination beacon</button>
      <p style={{ color: '#475569', marginBottom: 5 }}>Connect your consent manager after an explicit advertising opt-in:</p>
      <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', background: '#f1f5f9', borderRadius: 8, padding: 12 }}>{'window.ShopnoAdvertisingConsent = true;\nwindow.dispatchEvent(new Event("shopno:advertising-consent"));'}</pre>
      <small style={{ color: '#64748b' }}>For a rejection, set ShopnoAdvertisingConsent to false and dispatch the same event. Do not set it to true before the visitor opts in.</small>
    </section>
    {error && <p role="alert" style={{ color: '#b91c1c' }}>{error}</p>}
    {message && <p role="status" style={{ color: '#166534' }}>{message}</p>}
    {loading ? <p>Loading your campaign workspace…</p> : !advertiser ? <section style={card}>
      <h2>Advertiser profile (same Shopnoltd login)</h2><p>You do not need to create another Shopnoltd login. This creates an advertiser profile linked to your current signed-in account. Your existing account, email and password stay the same. Approval is required before campaign submission.</p>
      <form onSubmit={register} style={{ display: 'grid', gridTemplateColumns: 'minmax(220px,1fr) auto', gap: 12, alignItems: 'end' }}>
        <label>Business or advertiser name<input style={field} required minLength={2} maxLength={200} value={advertiserName} onChange={e => setAdvertiserName(e.target.value)} placeholder="Your business or organization" /></label>
        <button style={button} disabled={busy}>{busy ? 'Submitting…' : 'Apply as advertiser'}</button>
      </form>
    </section> : <>
      <WalletTopUp currency={form.currency} />
      <section style={{ ...card, marginBottom: 18 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}><h2 style={{ marginTop: 0 }}>Advertiser status: <span style={{ textTransform: 'capitalize' }}>{advertiser.status}</span></h2><Link to="/wallet" style={{ color: '#0369a1', fontWeight: 750 }}>Open full wallet</Link></div>
        {advertiser.status !== 'approved' ? <p>Your advertiser profile is awaiting platform review. Campaign submission unlocks after approval.</p> : <form onSubmit={submit} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(230px,1fr))', gap: 14 }}>
          <label>Campaign name<input style={field} required minLength={2} maxLength={160} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label>
          <label>Destination website (HTTPS)<input style={field} type="url" required placeholder="https://example.com/landing-page" value={form.destination_url} onChange={e => setForm({ ...form, destination_url: e.target.value })} /></label>
          <label>Objective<select style={field} value={form.objective} onChange={e => setForm({ ...form, objective: e.target.value })}><option value="website_visits">Website visits</option><option value="lead_generation">Lead generation</option><option value="product_awareness">Product awareness</option></select></label>
          <div style={{ gridColumn: '1 / -1', display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 14 }}>
            {form.currency === 'USD' && <div style={{ gridColumn: '1 / -1', display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {[['Starter', '10', '1000'], ['Growth', '25', '2500'], ['Pro', '50', '5000']].map(([name, price, visits]) => <button key={name} type="button" aria-pressed={form.budget === price && form.requested_visits === visits} onClick={() => setForm(current => ({ ...current, budget: price, requested_visits: visits }))} style={{ ...button, background: form.budget === price && form.requested_visits === visits ? '#0369a1' : '#64748b' }}>{name}: {visits} visits - USD {price}</button>)}
            </div>}
            <label>Budget ({form.currency})<input style={field} type="number" min="10" step="0.01" required value={form.budget} onChange={e => setForm({ ...form, budget: e.target.value })} /></label>
            <label>Target qualified visits<input style={field} type="number" min="1" step="1" required value={form.requested_visits} onChange={e => setForm({ ...form, requested_visits: e.target.value })} /></label>
            <small style={{ gridColumn: '1 / -1', color: '#64748b' }}>Set a budget and target for the selected currency. No automatic FX conversion is applied.</small>
          </div>
          <label>Currency<select style={field} value={form.currency} onChange={e => setForm(current => ({ ...current, currency: e.target.value, budget: '', requested_visits: '' }))}>{['USD','BDT','EUR','GBP','CAD','AUD','INR','SGD','HKD','NZD','CHF'].map(c => <option key={c}>{c}</option>)}</select></label>
          <CountryPicker value={form.target_countries} onChange={v => setForm(current => ({ ...current, target_countries: v }))} />
          <details style={{ gridColumn: '1 / -1' }}><summary style={{ cursor: 'pointer' }}>Advanced: tracking tags (UTM)</summary>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(230px,1fr))', gap: 14, marginTop: 10 }}>
          <label>UTM source (empty for smart links)<input style={field} maxLength={100} value={form.utm_source} onChange={e => setForm({ ...form, utm_source: e.target.value })} placeholder="shopnoltd" /></label>
          <label>UTM medium (empty for smart links)<input style={field} maxLength={100} value={form.utm_medium} onChange={e => setForm({ ...form, utm_medium: e.target.value })} placeholder="referral" /></label>
          <label>UTM campaign<input style={field} maxLength={100} value={form.utm_campaign} onChange={e => setForm({ ...form, utm_campaign: e.target.value })} placeholder="Auto-generated from campaign name" /></label>
          </div></details>
          <fieldset style={{ gridColumn: '1 / -1', border: '1px solid #cbd5e1', borderRadius: 10, padding: 14 }}>
            <legend>Preferred promotion channels</legend>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 10 }}>
              {CHANNELS.map(([value, label]) => <label key={value} style={{ display: 'flex', gap: 8, alignItems: 'center' }}><input type="checkbox" checked={form.requested_channels.includes(value)} onChange={() => toggleChannel(value)} />{label}</label>)}
            </div>
          </fieldset>
          <small style={{ gridColumn: '1 / -1', color: '#64748b' }}>Self-serve wallet payment and live metering currently support verified publisher websites only. Other selected channels are proposal preferences and are not automatically delivered.</small>
          <label style={{ gridColumn: '1 / -1' }}>Campaign brief<textarea style={{ ...field, minHeight: 100 }} maxLength={2000} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} placeholder="Describe your audience, offer and campaign requirements." /></label>
          <div style={{ gridColumn: '1 / -1' }}><button style={button} disabled={busy}>{busy ? 'Submitting…' : 'Submit promotion brief'}</button></div>
        </form>}
      </section>
      <section style={card}>
        <h2 style={{ marginTop: 0 }}>Your promotion requests</h2>
        {campaigns.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Campaign</th><th style={{ padding: 9 }}>Budget / target</th><th style={{ padding: 9 }}>Status</th><th style={{ padding: 9 }}>Destination</th></tr></thead><tbody>{campaigns.map(c => <tr key={c.id}><td style={{ padding: 9 }}>{c.name}</td><td style={{ padding: 9 }}>{money(c.budget_minor,c.currency)} / {(c.requested_visits || 0).toLocaleString()} visits</td><td style={{ padding: 9 }}><Progress status={c.status} /></td><td style={{ padding: 9 }}><a href={c.destination_url} target="_blank" rel="noreferrer">Open site</a></td></tr>)}</tbody></table></div> : <p>No promotion requests yet.</p>}
      </section>
    </>}
    {admin && <section style={{ ...card, marginTop: 18 }}>
      <h2 style={{ marginTop: 0 }}>Growth Marketplace financials</h2>
      <p style={{ color: '#64748b', marginTop: 0 }}>Amounts are reconciled from consented, signed, deduplicated landing visits. Publisher shares follow each approved publisher's revenue-share basis points; the remainder is retained as Shopnoltd platform revenue.</p>
      {adminRevenue.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Currency</th><th style={{ padding: 9 }}>Verified visits</th><th style={{ padding: 9 }}>Gross metered</th><th style={{ padding: 9 }}>Publisher total</th><th style={{ padding: 9 }}>Publisher accrued</th><th style={{ padding: 9 }}>Publisher pending</th><th style={{ padding: 9 }}>Publisher settled</th><th style={{ padding: 9 }}>Shopnoltd revenue</th></tr></thead><tbody>{adminRevenue.map(x => <tr key={x.currency}><td style={{ padding: 9 }}>{x.currency}</td><td style={{ padding: 9 }}>{Number(x.verified_visits).toLocaleString()}</td><td style={{ padding: 9 }}>{Number(x.gross).toFixed(6)}</td><td style={{ padding: 9 }}>{Number(x.publisher_earnings).toFixed(6)}</td><td style={{ padding: 9 }}>{Number(x.publisher_accrued).toFixed(6)}</td><td style={{ padding: 9 }}>{Number(x.publisher_pending).toFixed(6)}</td><td style={{ padding: 9 }}>{Number(x.publisher_settled).toFixed(6)}</td><td style={{ padding: 9, fontWeight: 750 }}>{Number(x.shopnoltd_revenue).toFixed(6)}</td></tr>)}</tbody></table></div> : <p>No verified paid visits have been allocated yet. This is not a wallet balance or a forecast.</p>}
      <button type="button" style={button} disabled={busy} onClick={async () => { setBusy(true); setError(''); try { const result = await request('/traffic/admin/publisher-payouts/settle', { method: 'POST' }); setMessage('Publisher payout settlement checked: ' + (result.processed_batches || 0) + ' batch(es) processed.'); await refreshAdminQueues() } catch (e) { setError(e.message || 'Publisher payout settlement failed') } finally { setBusy(false) } }}>Process / retry publisher payouts</button>
    </section>}
    {admin && <section style={{ ...card, marginTop: 18 }}>
      <h2 style={{ marginTop: 0 }}>Platform review queue</h2>
      {adminCampaigns.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Campaign / owner</th><th style={{ padding: 9 }}>Budget</th><th style={{ padding: 9 }}>Status</th><th style={{ padding: 9 }}>Review</th></tr></thead><tbody>{adminCampaigns.map(c => <tr key={c.id}><td style={{ padding: 9 }}>{c.name}<div style={{ fontSize: 12, color: '#64748b' }}>{c.owner_user_id}</div></td><td style={{ padding: 9 }}>{money(c.budget_minor,c.currency)}</td><td style={{ padding: 9 }}>{c.status.replaceAll('_',' ')}</td><td style={{ padding: 9, display: 'flex', gap: 6, flexWrap: 'wrap' }}>{c.status === 'pending_review' && <><button style={button} disabled={busy} onClick={() => reviewCampaign(c.id,'approved_for_planning')}>Approve for planning</button><button style={{ ...button, background: '#991b1b' }} disabled={busy} onClick={() => reviewCampaign(c.id,'rejected')}>Reject</button></>}{['approved_for_planning','awaiting_supply'].includes(c.status) && <button style={button} disabled={busy} onClick={() => loadPublisherCandidates(c.id)}>Find publisher candidates</button>}</td></tr>)}</tbody></table></div> : <p>No campaign requests awaiting review.</p>}
      {Object.entries(candidateResults).map(([campaignId, result]) => <div key={campaignId} style={{ marginTop: 14, padding: 14, border: '1px solid #cbd5e1', borderRadius: 10 }}>
        <strong>Publisher candidates for campaign {campaignId.slice(0, 8)}</strong>
        <p style={{ color: '#475569', fontSize: 13 }}>{result.notice || result.matching_status}</p>
        {result.candidates?.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 8 }}>Publisher</th><th style={{ padding: 8 }}>Website</th><th style={{ padding: 8 }}>Placement</th><th style={{ padding: 8 }}>Country suitability</th></tr></thead><tbody>{result.candidates.map(x => <tr key={x.zone_id}><td style={{ padding: 8 }}>{x.publisher_name}</td><td style={{ padding: 8 }}>{x.domain}</td><td style={{ padding: 8 }}>{x.zone_name} ({x.width}×{x.height})</td><td style={{ padding: 8 }}>Manual review required</td></tr>)}</tbody></table></div> : <p>No eligible verified placements found yet.</p>}
      </div>)}
      <p style={{ color: '#64748b', fontSize: 13 }}>Approval lets the advertiser pay and start delivery. Traffic volume is not guaranteed.</p>
    </section>}
    {admin && <section style={{ ...card, marginTop: 18 }}>
      <h2 style={{ marginTop: 0 }}>Advertiser applications</h2>
      {adminAdvertisers.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Business</th><th style={{ padding: 9 }}>Owner</th><th style={{ padding: 9 }}>Status</th><th style={{ padding: 9 }}>Action</th></tr></thead><tbody>{adminAdvertisers.map(x => <tr key={x.id}><td style={{ padding: 9 }}>{x.legal_name || 'Advertiser'}</td><td style={{ padding: 9 }}>{x.owner_user_id}</td><td style={{ padding: 9 }}>{x.status}</td><td style={{ padding: 9 }}>{x.status !== 'approved' && <button style={button} disabled={busy} onClick={() => approveAccount('advertisers', x.id)}>Approve</button>}</td></tr>)}</tbody></table></div> : <p>No advertiser applications.</p>}
    </section>}
    {admin && <section style={{ ...card, marginTop: 18 }}>
      <h2 style={{ marginTop: 0 }}>Verified publisher inventory</h2>
      {adminInventory.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Publisher</th><th style={{ padding: 9 }}>Website</th><th style={{ padding: 9 }}>Placement</th><th style={{ padding: 9 }}>Size</th><th style={{ padding: 9 }}>Status</th></tr></thead><tbody>{adminInventory.map((x, i) => <tr key={x.zone_id || x.site_id + '-' + i}><td style={{ padding: 9 }}>{x.display_name}</td><td style={{ padding: 9 }}>{x.domain}</td><td style={{ padding: 9 }}>{x.zone_name || 'No placement'}</td><td style={{ padding: 9 }}>{x.width && x.height ? x.width + ' × ' + x.height : '—'}</td><td style={{ padding: 9 }}>{x.zone_status || 'Needs placement'}</td></tr>)}</tbody></table></div> : <p>No verified publisher inventory available yet.</p>}
      <p style={{ color: '#64748b', fontSize: 13 }}>This is a verified-supply inventory view, not an automatic campaign match or serving authorization.</p>
    </section>}
    {admin && <section style={{ ...card, marginTop: 18 }}>
      <h2 style={{ marginTop: 0 }}>Publisher applications</h2>
      {adminPublishers.length ? <div style={{ overflowX: 'auto' }}><table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}><thead><tr><th style={{ padding: 9 }}>Publisher</th><th style={{ padding: 9 }}>Owner</th><th style={{ padding: 9 }}>Status</th><th style={{ padding: 9 }}>Revenue share</th><th style={{ padding: 9 }}>Action</th></tr></thead><tbody>{adminPublishers.map(x => <tr key={x.id}><td style={{ padding: 9 }}>{x.display_name}</td><td style={{ padding: 9 }}>{x.owner_user_id}</td><td style={{ padding: 9 }}>{x.status}</td><td style={{ padding: 9 }}>{x.revenue_share_bps == null ? 'Pending' : (x.revenue_share_bps / 100) + '%'}</td><td style={{ padding: 9 }}>{x.status !== 'approved' && <button style={button} disabled={busy} onClick={() => approveAccount('publishers', x.id)}>Approve</button>}</td></tr>)}</tbody></table></div> : <p>No publisher applications.</p>}
      <p style={{ color: '#64748b', fontSize: 13 }}>Account approval does not activate ad serving, traffic delivery, billing or payouts.</p>
    </section>}
    {admin && <section style={{ ...card, marginTop: 18 }}>
      <h2 style={{ marginTop: 0 }}>Publisher payout settlement</h2>
      <p style={{ color: '#475569' }}>Accrued verified-visit earnings are grouped by publisher and currency, then credited to each publisher's Shopnoltd wallet. Every batch has a durable idempotency key.</p>
      <button type="button" style={button} disabled={busy} onClick={settlePublisherEarnings}>{busy ? 'Processing…' : 'Settle pending publisher earnings'}</button>
    </section>}
  </main>
}
