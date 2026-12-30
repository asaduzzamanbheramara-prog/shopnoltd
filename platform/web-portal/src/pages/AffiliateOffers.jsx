import React, { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { authenticatedRequest, FINANCIAL_API_URL } from '../lib/financialApi'
import { resolveAffiliateTaskUrl } from '../lib/affiliateTaskUrl'
import { isPlatformAdmin } from '../lib/jwt'

// Public discovery uses the unified API, not the legacy API host.
// Override with VITE_AFFILIATE_PUBLIC_API_URL when a custom API domain is configured.
const AFFILIATE_PUBLIC_API_URL = import.meta.env.VITE_AFFILIATE_PUBLIC_API_URL || 'https://shopnoltd-unified-api-akda.onrender.com'

const shell = { maxWidth: 1120, margin: '0 auto', padding: '32px 18px 72px', fontFamily: 'system-ui,sans-serif', color: '#172033' }
const panel = { border: '1px solid #e2e8f0', borderRadius: 14, padding: 18, background: '#fff' }
const button = { border: 0, borderRadius: 9, padding: '10px 14px', background: '#0369a1', color: '#fff', fontWeight: 700, cursor: 'pointer' }
const money = (value, currency = 'USD') => { try { return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(Number(value || 0)) } catch { return Number(value || 0).toFixed(2) + ' ' + currency } }

export default function AffiliateOffers() {
  const { slug } = useParams()
  const [offers, setOffers] = useState([])
  const [publicOffers, setPublicOffers] = useState([])
  const [publicLoading, setPublicLoading] = useState(false)
  const [publicError, setPublicError] = useState('')
  const [summary, setSummary] = useState(null)
  const [rate, setRate] = useState(null)
  const [adminOffers, setAdminOffers] = useState([])
  const [adminSummary, setAdminSummary] = useState({})
  const [adminEvents, setAdminEvents] = useState([])
  const [providerRefs, setProviderRefs] = useState({})
  const [sandboxSummary, setSandboxSummary] = useState(null)
  const [sandboxAdmin, setSandboxAdmin] = useState(null)
  const [sandboxPayout, setSandboxPayout] = useState('1.00')
  const [sandboxShare, setSandboxShare] = useState(70)
  const [links, setLinks] = useState({})
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [hasLoaded, setHasLoaded] = useState(false)
  const [startingTask, setStartingTask] = useState(false)
  const [syncingAffmine, setSyncingAffmine] = useState(false)
  const [shareEdits, setShareEdits] = useState({})
  const [newOffer, setNewOffer] = useState({ network_offer_id: '', title: '', tracking_url: '', click_param: 's1', network_payout: '', countries: '', currency: 'USD', user_share_percent: 70, incentive_allowed: false })
  const loggedIn = Boolean(localStorage.getItem('shopno_token'))
  const admin = loggedIn && isPlatformAdmin()
  const bdtEstimate = amount => rate ? '≈ ৳' + (Number(amount || 0) * Number(rate.rate)).toLocaleString('en-BD', { maximumFractionDigits: 2 }) : 'BDT rate unavailable'

  const load = useCallback(async () => {
    if (!loggedIn) return
    setLoading(true); setError('')
    try {
      const [offersData, summaryData, rateData] = await Promise.all([
        authenticatedRequest('/api/v1/affiliate/offers'),
        authenticatedRequest('/api/v1/affiliate/me/summary'),
        authenticatedRequest('/api/v1/affiliate/rates/usd-bdt').catch(() => null),
      ])
      setOffers(Array.isArray(offersData) ? offersData : [])
      setSummary(summaryData)
      setRate(rateData)
      const sandboxData = await authenticatedRequest('/api/v1/affiliate/sandbox/me/summary').catch(() => null)
      setSandboxSummary(sandboxData)
      if (admin) {
        const [adminRows, adminTotals, eventRows] = await Promise.all([
          authenticatedRequest('/api/v1/affiliate/admin/offers'),
          authenticatedRequest('/api/v1/affiliate/admin/summary'),
          authenticatedRequest('/api/v1/affiliate/admin/adgem/events'),
        ])
        setAdminOffers(Array.isArray(adminRows) ? adminRows : [])
        setAdminSummary(adminTotals || {})
        setAdminEvents(Array.isArray(eventRows) ? eventRows : [])
        const sandboxTotals = await authenticatedRequest('/api/v1/affiliate/sandbox/admin/summary').catch(() => null)
        setSandboxAdmin(sandboxTotals || null)
      }
    } catch (e) { setError(e.message || 'Could not load affiliate data') }
    finally { setLoading(false); setHasLoaded(true) }
  }, [loggedIn, admin])

  useEffect(() => { load() }, [load])

  // Visitors can discover only offers already approved for incentivized promotion.
  // Task start and attribution remain authenticated in the API.
  useEffect(() => {
    if (loggedIn || slug) return
    let cancelled = false
    setPublicLoading(true)
    setPublicError('')
    fetch(`${AFFILIATE_PUBLIC_API_URL.replace(/\/+$/, '')}/api/v1/affiliate/offers/public`, {
      headers: { Accept: 'application/json' },
    }).then(async response => {
      if (!response.ok) throw new Error(`Offer service unavailable (${response.status})`)
      const data = await response.json()
      if (!Array.isArray(data)) throw new Error('Unexpected public offer response')
      if (!cancelled) setPublicOffers(data)
    }).catch(error => {
      if (!cancelled) setPublicError(error.message || 'Could not load verified tasks')
    }).finally(() => {
      if (!cancelled) setPublicLoading(false)
    })
    return () => { cancelled = true }
  }, [loggedIn, slug])

  async function simulateEarning() {
    setError(''); setMessage('')
    try {
      const result = await authenticatedRequest('/api/v1/affiliate/sandbox/simulate', {
        method: 'POST',
        body: JSON.stringify({ network_payout_usd: Number(sandboxPayout), user_share_percent: Number(sandboxShare) }),
      })
      setMessage('Sandbox conversion created: user ' + money(result.simulated_user_amount) + ', Shopnoltd ' + money(result.simulated_platform_amount) + '. This is simulated only; no wallet credit.')
      await load()
    } catch (e) { setError(e.message || 'Sandbox simulation failed') }
  }

  async function resetSandbox() {
    setError(''); setMessage('')
    try {
      const result = await authenticatedRequest('/api/v1/affiliate/sandbox/me/reset', { method: 'DELETE' })
      setMessage('Removed ' + result.deleted_test_records + ' of your sandbox test records. Wallet unchanged.')
      await load()
    } catch (e) { setError(e.message || 'Could not reset sandbox records') }
  }

  async function startTask(offer) {
    if (startingTask) return
    setError(''); setMessage(''); setStartingTask(true)
    try {
      const result = await authenticatedRequest('/api/v1/affiliate/offers/' + offer.id + '/start', { method: 'POST' })
      const destination = resolveAffiliateTaskUrl(result?.url, FINANCIAL_API_URL)
      window.location.assign(destination)
    } catch (e) { setError(e.message || 'Could not start this task') }
    finally { setStartingTask(false) }
  }

  async function createLink(offer) {
    setError(''); setMessage('')
    try {
      const result = await authenticatedRequest('/api/v1/affiliate/offers/' + offer.id + '/start', { method: 'POST' })
      setLinks(current => ({ ...current, [offer.id]: result.url }))
      try { await navigator.clipboard.writeText(result.url); setMessage('Your personal tracking link was copied. Share this link to attribute eligible clicks to your account.') }
      catch { setMessage('Your personal tracking link is ready below. Copy it to share.') }
    } catch (e) { setError(e.message || 'Could not create a tracking link') }
  }

  async function updateShare(offerId) {
    setError(''); setMessage('')
    try {
      await authenticatedRequest('/api/v1/affiliate/admin/offers/' + offerId + '/commission', {
        method: 'PATCH', body: JSON.stringify({ user_share_percent: Number(shareEdits[offerId]) }),
      })
      setMessage('Commission split updated for future conversions. Existing conversion snapshots are not changed.')
      await load()
    } catch (e) { setError(e.message || 'Commission update failed') }
  }

  async function toggleEligibility(offer) {
    setError(''); setMessage('')
    try {
      await authenticatedRequest('/api/v1/affiliate/admin/offers/' + offer.id + '/eligibility', { method: 'PATCH', body: JSON.stringify({ incentive_allowed: !offer.incentive_allowed }) })
      setMessage('Offer incentive eligibility updated. Disabling incentive permission automatically pauses the offer.')
      await load()
    } catch (e) { setError(e.message || 'Eligibility update failed') }
  }

  async function setOfferStatus(offer, action) {
    setError(''); setMessage('')
    try {
      await authenticatedRequest('/api/v1/affiliate/admin/offers/' + offer.id + '/' + action, { method: 'POST' })
      setMessage('Offer status updated.')
      await load()
    } catch (e) { setError(e.message || 'Offer status update failed') }
  }

  async function syncAffmine() {
    setError(''); setMessage(''); setSyncingAffmine(true)
    try {
      const result = await authenticatedRequest('/api/v1/affiliate/admin/sync-affmine', { method: 'POST' })
      setMessage('Affmine sync complete: ' + result.inserted + ' new drafts, ' + result.updated + ' updated, ' + result.skipped_invalid_currency + ' invalid-currency offers skipped. No offers were activated and no incentives were enabled.')
      await load()
    } catch (e) { setError(e.message || 'Affmine campaign sync failed') }
    finally { setSyncingAffmine(false) }
  }

  async function approveAdGemEvent(requestId) {
    setError(''); setMessage('')
    try {
      await authenticatedRequest('/api/v1/affiliate/admin/adgem/events/' + encodeURIComponent(requestId) + '/approve', { method: 'POST' })
      setMessage('Conversion approved for reconciliation. It is not payable until Shopnoltd receives the provider payout.')
      await load()
    } catch (e) { setError(e.message || 'Conversion approval failed') }
  }

  async function markProviderPaid(txn) {
    const reference = String(providerRefs[txn] || '').trim()
    if (!reference) { setError('Enter the actual provider payout reference before marking funds received.'); return }
    setError(''); setMessage('')
    try {
      await authenticatedRequest('/api/v1/affiliate/admin/conversions/' + encodeURIComponent(txn) + '/provider-paid', {
        method: 'POST', body: JSON.stringify({ provider_payment_reference: reference }),
      })
      setMessage('Provider payout marked received. The user wallet is still unchanged until settlement is run.')
      await load()
    } catch (e) { setError(e.message || 'Provider payout reconciliation failed') }
  }

  async function settleConversion(txn) {
    setError(''); setMessage('')
    try {
      const result = await authenticatedRequest('/api/v1/affiliate/admin/conversions/' + encodeURIComponent(txn) + '/settle', { method: 'POST' })
      setMessage('Wallet settlement confirmed. Payment transaction: ' + result.wallet_transaction_id)
      await load()
    } catch (e) { setError(e.message || 'Wallet settlement failed') }
  }

  async function addOffer(event) {
    event.preventDefault(); setError(''); setMessage('')
    try {
      await authenticatedRequest('/api/v1/affiliate/admin/offers', { method: 'POST', body: JSON.stringify({ ...newOffer, network_payout: Number(newOffer.network_payout), user_share_percent: Number(newOffer.user_share_percent), currency: newOffer.currency }) })
      setNewOffer({ network_offer_id: '', title: '', tracking_url: '', click_param: 's1', network_payout: '', countries: '', currency: 'USD', user_share_percent: 70, incentive_allowed: false })
      setMessage('Offer added as Draft. Activate it only after written confirmation that Shopnoltd\'s incentivized task model and traffic source are permitted.')
      await load()
    } catch (e) { setError(e.message || 'Offer could not be added') }
  }

  if (slug) {
    const detailOffer = offers.find(item => String(item.id) === String(slug))
    if (!loggedIn) return <main style={shell}><h1>Sign in to view this task</h1><p>Task availability and reward information are account- and location-specific.</p><Link to="/login" style={button}>Sign in</Link></main>
    return <main style={shell}>
      <p><Link to="/offers">← Back to available tasks</Link></p>
      {error && <p role="alert" style={{ ...panel, borderColor: '#fca5a5', color: '#991b1b' }}>{error}</p>}
      {message && <p role="status" style={{ ...panel, borderColor: '#86efac', color: '#166534' }}>{message}</p>}
      {!detailOffer && !hasLoaded && <section style={panel}><p>Checking task availability for your account…</p></section>}
      {!detailOffer && hasLoaded && error && <section style={panel}><h1>Could not verify this task</h1><p>We could not confirm task availability right now. Your account and reward records have not been changed.</p><button type="button" style={button} onClick={load} disabled={loading}>{loading ? 'Checking…' : 'Try again'}</button></section>}
      {!detailOffer && hasLoaded && !error && <section style={panel}><h1>Task unavailable</h1><p>This task is not currently available for your account, country or device. It may have been paused or its eligibility may have changed.</p><Link to="/offers">Browse available tasks</Link></section>}
      {detailOffer && <article style={{ ...panel, maxWidth: 760, margin: '24px auto' }}>
        <b style={{ color: '#0369a1' }}>SHOPNOLTD TASK DETAILS</b>
        <h1 style={{ fontSize: 'clamp(28px,4vw,40px)' }}>{detailOffer.title}</h1>
        <p style={{ color: '#047857', fontWeight: 800, fontSize: 22 }}>Potential reward: {money(detailOffer.reward_amount, detailOffer.currency)}</p>
        <h2>Before you start</h2>
        <ul style={{ lineHeight: 1.8, paddingLeft: 22 }}>
          <li>Review the advertiser's instructions, eligibility rules, privacy notice and terms on the destination page.</li>
          <li>Only complete actions you genuinely choose to do and are eligible for. Do not make purchases or provide sensitive information unless you independently understand and accept the advertiser's terms.</li>
          <li>Some actions or traffic sources may not qualify. A click is not a completed conversion and does not guarantee a reward.</li>
          <li>Rewards remain subject to advertiser/network validation and Shopnoltd's confirmation of the corresponding provider payment.</li>
        </ul>
        <p style={{ color: '#64748b', fontSize: 13 }}>The available feed currently supplies the task title and potential reward only; it does not supply full campaign instructions. The advertiser's landing page is the authoritative source for task requirements.</p>
        <button type="button" style={button} disabled={startingTask} onClick={() => startTask(detailOffer)}>{startingTask ? 'Preparing task…' : 'Continue to advertiser task'}</button>
      </article>}
    </main>
  }

  if (!loggedIn) return <main style={shell}>
    <header style={{ marginBottom: 24 }}><b style={{ color: '#0284c7' }}>SHOPNOLTD PARTNER PROGRAM</b><h1 style={{ fontSize: 'clamp(30px,5vw,44px)' }}>Affiliate Offers &amp; Earnings</h1><p>Browse verified tasks available to visitors. Sign in or create a free Shopnoltd account to start a task, receive personal tracking and view approved earnings.</p></header>
    <section style={{ ...panel, marginBottom: 18 }}><h2 style={{ marginTop: 0 }}>Available verified tasks</h2><p style={{ color: '#64748b' }}>Only active offers whose provider terms permit incentivized promotion are shown. A click is not a conversion and does not guarantee a reward.</p>
      {publicLoading && <p>Loading approved tasks…</p>}
      {publicError && <p role="alert" style={{ color: '#991b1b' }}>{publicError}</p>}
      {!publicLoading && !publicError && publicOffers.length === 0 && <p>No verified tasks are currently available. New tasks will appear here after provider approval and eligibility checks.</p>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,260px),1fr))', gap: 12 }}>
        {publicOffers.map(offer => <article key={offer.id} style={{ ...panel, display: 'flex', flexDirection: 'column', gap: 8 }}><b style={{ color: '#0369a1' }}>Verified Shopnoltd task</b><h3 style={{ margin: 0 }}>{offer.title}</h3><p style={{ margin: 0, color: '#047857', fontWeight: 800 }}>Potential reward: {money(offer.reward_amount, offer.currency)}</p><small style={{ color: '#64748b' }}>Reward is subject to provider validation and actual payout to Shopnoltd.</small><Link to="/login" style={{ ...button, display: 'inline-block', textAlign: 'center', textDecoration: 'none' }}>Sign in to start</Link></article>)}
      </div>
    </section>
    <section style={panel}><h2>Sign in to earn and track rewards</h2><p>Your personal task links, conversion status and earnings are tied to your verified Shopnoltd account.</p><Link to="/login" style={{ ...button, display: 'inline-block', textDecoration: 'none' }}>Sign in</Link> <Link to="/register" style={{ marginLeft: 10 }}>Create account</Link></section>
  </main>

  return <main style={shell}>
    <header style={{ marginBottom: 24 }}>
      <b style={{ color: '#0284c7' }}>SHOPNOLTD PARTNER PROGRAM</b>
      <h1 style={{ fontSize: 'clamp(30px,5vw,44px)', marginBottom: 8 }}>Affiliate Offers &amp; Earnings</h1>
      <p style={{ maxWidth: 820, color: '#64748b', lineHeight: 1.7 }}>Choose a Shopnoltd-managed task, generate your personal tracking link and follow the displayed conditions honestly. Shopnoltd manages your task support, earnings records and payout communication. You do not need a separate affiliate-network account or direct network support contact. The task destination may be operated by an advertiser; required terms and disclosures remain applicable. Rewards depend on verified approval and actual network payment; clicks alone do not earn money.</p>
    </header>

    {error && <p role="alert" style={{ ...panel, borderColor: '#fca5a5', color: '#991b1b' }}>{error}</p>}
    {message && <p role="status" style={{ ...panel, borderColor: '#86efac', color: '#166534' }}>{message}</p>}
    {loading && <p>Loading your affiliate data…</p>}

    <section style={{ ...panel, marginBottom: 18 }}>
      <h2 style={{ marginTop: 0 }}>My performance</h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))', gap: 12 }}>
        <Metric label="Tracked clicks" value={summary?.clicks ?? '—'} />
        <Metric label="Conversions" value={summary?.conversions ?? '—'} />
        <Metric label="Pending" value={money(summary?.pending?.amount_usd)} detail={bdtEstimate(summary?.pending?.amount_usd)} />
        <Metric label="Approved, unpaid" value={money(summary?.approved_unpaid?.amount_usd)} detail={bdtEstimate(summary?.approved_unpaid?.amount_usd)} />
        <Metric label="Payable" value={money(summary?.payable?.amount_usd)} detail={bdtEstimate(summary?.payable?.amount_usd)} />
        <Metric label="Paid" value={money(summary?.paid?.amount_usd)} detail={bdtEstimate(summary?.paid?.amount_usd)} />
      </div>
      <p style={{ color: '#64748b', fontSize: 13 }}>Rewards become payable only after provider approval and Shopnoltd confirms the corresponding payout was received. The Paid amount reflects completed wallet settlements; pending and approved-unpaid amounts are not spendable.</p>
      {rate ? <p style={{ fontSize: 13, color: '#475569' }}>Current USD/BDT reference: ৳{Number(rate.rate).toFixed(4)} per USD · {rate.source || 'Exchange service'} · {rate.fetched_at || 'Timestamp unavailable'}</p> : <p style={{ fontSize: 13, color: '#92400e' }}>Live USD/BDT reference is temporarily unavailable; no estimated BDT value is shown.</p>}
    </section>

    {admin && sandboxSummary?.enabled && <section style={{ ...panel, marginBottom: 18, borderStyle: 'dashed', borderColor: '#d97706' }}>
      <h2 style={{ marginTop: 0 }}>Earnings Sandbox — Test Only</h2>
      <p style={{ color: '#92400e', fontWeight: 700 }}>These are simulated figures, not real partner earnings, not payable, and never added to your wallet.</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 12, alignItems: 'end' }}>
        <label>Mock network payout (USD)<input type="number" min="0.01" max="1000" step="0.01" value={sandboxPayout} onChange={e => setSandboxPayout(e.target.value)} style={{ display: 'block', width: '100%', padding: 9, boxSizing: 'border-box' }} /></label>
        <label>User share (%)<input type="number" min="0" max="90" step="1" value={sandboxShare} onChange={e => setSandboxShare(e.target.value)} style={{ display: 'block', width: '100%', padding: 9, boxSizing: 'border-box' }} /></label>
        <button type="button" style={button} onClick={simulateEarning}>Create mock conversion</button>
        <button type="button" style={{ ...button, background: '#475569' }} onClick={resetSandbox}>Reset my test records</button>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 12, marginTop: 14 }}>
        <Metric label="Sandbox conversions" value={sandboxSummary?.conversions ?? 0} />
        <Metric label="Mock network total" value={money(sandboxSummary?.simulated_network_payout_usd)} />
        <Metric label="Mock user share" value={money(sandboxSummary?.simulated_user_amount_usd)} />
      </div>
      <small style={{ color: '#64748b' }}>Separate sandbox storage. Reset deletes only your sandbox records; real conversions and wallet balances are untouched.</small>
    </section>}

    <section>
      <h2>Shopnoltd tasks available to your account</h2>
      <p style={{ color: '#64748b', fontSize: 13 }}>{offers.length} available task{offers.length === 1 ? '' : 's'} - Each card shows only your reward. Availability is filtered automatically for your account.</p>
      {offers.length === 0 && !loading && <div style={panel}><p>No approved tasks are currently available for your account. New tasks appear only after their terms and permitted promotion methods are verified.</p></div>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,280px),1fr))', gap: 14 }}>
        {offers.map(offer => <article key={offer.id} style={{ ...panel, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <b style={{ color: '#0369a1' }}>Shopnoltd task</b>
          <h3 style={{ margin: 0 }}>{offer.title}</h3>
          <Link to={'/offers/' + offer.id} style={{ color: '#0369a1', fontWeight: 700 }}>View task details</Link>
          <p style={{ margin: 0, color: '#047857', fontWeight: 700 }}>Your reward: {money(offer.reward_amount, offer.currency)}</p>
          <p style={{ margin: 0, color: '#64748b', fontSize: 13 }}>Task availability is checked for your account before a personal task link is created.</p>
          <button type="button" style={button} onClick={() => createLink(offer)}>Create shareable tracking link</button>
          {links[offer.id] && <div><label htmlFor={'affiliate-link-' + offer.id}>Your personal tracking link</label><input id={'affiliate-link-' + offer.id} readOnly value={links[offer.id]} style={{ width: '100%', boxSizing: 'border-box', padding: 9, marginTop: 5 }} /><button type="button" style={{ ...button, marginTop: 8 }} onClick={() => navigator.clipboard.writeText(links[offer.id])}>Copy link</button></div>}
        </article>)}
      </div>
    </section>

    {admin && <section style={{ marginTop: 36 }}>
      <h2>Admin Affiliate Center</h2>
      <div style={{ ...panel, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>Affmine Publisher API v1.0</h3>
        <p style={{ color: '#64748b', lineHeight: 1.6 }}>Import active campaigns from Affmine into Shopnoltd. Every imported campaign stays Draft and incentive-disabled until its tracking URL, click macro, campaign terms, GEO and incentivized-traffic permission are verified.</p>
        <button type="button" style={button} onClick={syncAffmine} disabled={syncingAffmine}>{syncingAffmine ? 'Syncing Affmine campaigns…' : 'Sync campaigns from Affmine'}</button>
        <small style={{ display: 'block', marginTop: 8, color: '#64748b' }}>Requires server-side AFFMINE_AFF_ID and AFFMINE_API_KEY. Credentials are never sent to the browser.</small>
      </div>
      <div style={{ ...panel, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>Network conversion summary</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 12 }}>
          {Object.entries(adminSummary).map(([status, data]) => <Metric key={status} label={status.replaceAll('_',' ')} value={money(data.user_share_usd)} detail={'Platform: ' + money(data.platform_share_usd)} />)}
        </div>
        <p style={{ color: '#64748b', fontSize: 13 }}>Provider revenue is not Shopnoltd cash received until matched to an actual payout statement. User rewards are settled only after this reconciliation.</p>
      </div>
      <div style={{ ...panel, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>AdGem conversion review &amp; settlement</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>Approve genuine signed conversions, record the actual provider payout reference when funds arrive, then settle the user's wallet. Do not enter a reference until the payout is visible in your publisher/payment account.</p>
        {adminEvents.length === 0 && <p>No AdGem conversion events have been received yet.</p>}
        <div style={{ display: 'grid', gap: 12 }}>
          {adminEvents.map(event => <article key={event.request_id} style={{ border: '1px solid #e2e8f0', borderRadius: 10, padding: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
              <b>{event.goal_name || event.offer_id || 'AdGem conversion'}</b>
              <b>{event.status}</b>
            </div>
            <p style={{ margin: '6px 0', color: '#64748b', fontSize: 13 }}>User: {event.user_id} · Provider payout: {money(event.network_payout)} · User reward: {money(event.user_amount)} · Shopnoltd share: {money(event.platform_amount)}</p>
            <small style={{ color: '#64748b' }}>Request {event.request_id} · Signature verified: {String(event.signature_verified)} · {event.created_at || ''}</small>
            {event.status === 'pending_review' && event.conversion_txn && <div style={{ marginTop: 10 }}><button type="button" style={button} onClick={() => approveAdGemEvent(event.request_id)}>Approve conversion</button></div>}
            {event.status === 'approved_unpaid' && event.conversion_txn && <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}><input aria-label="Provider payout reference" placeholder="Actual provider payout reference" value={providerRefs[event.conversion_txn] || ''} onChange={e => setProviderRefs(v => ({ ...v, [event.conversion_txn]: e.target.value }))} style={{ flex: '1 1 240px', padding: 9 }} /><button type="button" style={button} onClick={() => markProviderPaid(event.conversion_txn)}>Confirm provider funds received</button></div>}
            {event.status === 'payable' && event.conversion_txn && <div style={{ marginTop: 10 }}><p style={{ color: '#166534', fontSize: 13 }}>Provider payout reference: {event.provider_payment_reference || 'recorded'}</p><button type="button" style={button} onClick={() => settleConversion(event.conversion_txn)}>Settle user wallet</button></div>}
            {event.status === 'paid' && <p style={{ color: '#166534', fontSize: 13, marginBottom: 0 }}>Wallet transaction: {event.wallet_transaction_id || 'settled'}</p>}
          </article>)}
        </div>
      </div>
      {sandboxAdmin?.enabled && <div style={{ ...panel, marginBottom: 16, borderStyle: 'dashed', borderColor: '#d97706' }}>
        <h3 style={{ marginTop: 0 }}>Platform Sandbox Totals — Test Only</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(160px,1fr))', gap: 12 }}>
          <Metric label="Mock conversions" value={sandboxAdmin?.test_conversions ?? 0} />
          <Metric label="Mock user share" value={money(sandboxAdmin?.simulated_user_share_usd)} />
          <Metric label="Mock Shopnoltd share" value={money(sandboxAdmin?.simulated_platform_share_usd)} />
        </div>
        <small style={{ color: '#92400e' }}>Never included in real affiliate revenue, payable amounts, or wallet funds.</small>
      </div>}
      <form onSubmit={addOffer} style={{ ...panel, display: 'grid', gap: 10, marginBottom: 16 }}>
        <h3 style={{ margin: 0 }}>Add a network offer (admin only)</h3>
        <input required placeholder="Network offer ID" value={newOffer.network_offer_id} onChange={e => setNewOffer(v => ({ ...v, network_offer_id: e.target.value }))} />
        <input required placeholder="Offer title" value={newOffer.title} onChange={e => setNewOffer(v => ({ ...v, title: e.target.value }))} />
        <input required type="url" placeholder="HTTPS tracking URL" value={newOffer.tracking_url} onChange={e => setNewOffer(v => ({ ...v, tracking_url: e.target.value }))} />
        <input required placeholder="Network click-ID parameter (confirm in publisher macros)" value={newOffer.click_param} onChange={e => setNewOffer(v => ({ ...v, click_param: e.target.value }))} />
        <input required type="number" min="0.0001" step="0.0001" placeholder="Network payout (source currency)" value={newOffer.network_payout} onChange={e => setNewOffer(v => ({ ...v, network_payout: e.target.value }))} />
        <input placeholder="Currency ISO code, e.g. USD, EUR, BDT" maxLength={3} value={newOffer.currency} onChange={e => setNewOffer(v => ({ ...v, currency: e.target.value.toUpperCase() }))} />
        <input placeholder="Countries, e.g. US,CA or WORLDWIDE" value={newOffer.countries} onChange={e => setNewOffer(v => ({ ...v, countries: e.target.value }))} />
        <label>User commission percentage (platform keeps at least 10%) <input type="number" min="0" max="90" value={newOffer.user_share_percent} onChange={e => setNewOffer(v => ({ ...v, user_share_percent: e.target.value }))} /></label>
        <label><input type="checkbox" checked={newOffer.incentive_allowed} onChange={e => setNewOffer(v => ({ ...v, incentive_allowed: e.target.checked }))} /> I have verified that the advertiser explicitly permits incentivized promotion for this offer.</label>
        <button type="submit" style={button}>Add offer as Draft</button>
      </form>
      <div style={{ display: 'grid', gap: 10 }}>
        {adminOffers.map(offer => <div key={offer.id} style={{ ...panel, display: 'grid', gridTemplateColumns: 'minmax(0,1fr) auto', alignItems: 'center', gap: 12 }}>
          <div><b>{offer.title}</b><p style={{ margin: '4px 0', color: '#64748b', fontSize: 13 }}>#{offer.network_offer_id} · {offer.status} · Incentive permitted: {String(offer.incentive_allowed)}</p><small>Network payout {money(offer.network_payout, offer.currency)} · {offer.currency} · Platforms {offer.allowed_platform || 'unknown'} · Platform share {100 - Number(shareEdits[offer.id] ?? offer.user_share_percent)}%</small><div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }}><button type="button" style={{ ...button, background: '#475569' }} onClick={() => toggleEligibility(offer)}>{offer.incentive_allowed ? 'Revoke incentive permission' : 'Confirm incentive permission'}</button><button type="button" style={{ ...button, background: offer.status === 'active' ? '#b45309' : '#15803d' }} onClick={() => setOfferStatus(offer, offer.status === 'active' ? 'deactivate' : 'activate')}>{offer.status === 'active' ? 'Pause offer' : 'Activate offer'}</button></div></div>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}><input aria-label="User commission percentage" type="number" min="0" max="90" value={shareEdits[offer.id] ?? offer.user_share_percent} onChange={e => setShareEdits(v => ({ ...v, [offer.id]: e.target.value }))} style={{ width: 65, padding: 8 }} /><button type="button" style={button} onClick={() => updateShare(offer.id)}>Save split</button></div>
        </div>)}
      </div>
    </section>}
  </main>
}

function Metric({ label, value, detail }) {
  return <div style={{ background: '#f8fafc', borderRadius: 10, padding: 12 }}><small style={{ color: '#64748b', textTransform: 'capitalize' }}>{label}</small><div style={{ fontSize: 22, fontWeight: 800, marginTop: 4 }}>{value}</div>{detail && <small style={{ color: '#64748b' }}>{detail}</small>}</div>
}
