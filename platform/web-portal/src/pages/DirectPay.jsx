import { useEffect, useState } from 'react'
import { authenticatedRequest, createDirectPaymentIntent, getDirectPaymentAccounts, submitDirectPayment } from '../lib/financialApi'

import { badge, card, primary, statusName } from '../components/payUi'

const box = { display: 'block', width: '100%', boxSizing: 'border-box', padding: 10, margin: '4px 0', border: '2px solid #64748b', borderRadius: 6, background: '#fff', color: '#111' }

const shrink = file => new Promise((resolve, reject) => {
  const url = URL.createObjectURL(file)
  const img = new Image()
  img.onload = () => {
    const k = Math.min(1, 1200 / Math.max(img.width, img.height))
    const c = document.createElement('canvas')
    c.width = img.width * k; c.height = img.height * k
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height)
    URL.revokeObjectURL(url)
    const out = c.toDataURL('image/jpeg', 0.7)
    out.length > 400000 ? reject(new Error('Screenshot is too large. Crop it and try again.')) : resolve(out)
  }
  img.onerror = () => reject(new Error('Could not read this image.'))
  img.src = url
})

export default function DirectPay() {
  const [shot, setShot] = useState('')
  const [accounts, setAccounts] = useState([])
  const [registry, setRegistry] = useState([])
  const [history, setHistory] = useState([])
  const [accountId, setAccountId] = useState('')
  const [amount, setAmount] = useState('')
  const [intent, setIntent] = useState(null)
  const [txid, setTxid] = useState('')
  const [sender, setSender] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  const load = async () => {
    try {
      setAccounts((await getDirectPaymentAccounts()).accounts)
      setHistory((await authenticatedRequest('/api/v1/direct-payments/intents')).intents)
    } catch (e) { setMessage(e.message) }
  }
  useEffect(() => {
    load()
    const timer = setInterval(load, 15000)
    fetch(`${import.meta.env.VITE_PAYMENT_API_URL || 'https://payment-service.shopnoltd.dpdns.org'}/api/v1/payment-accounts/public`).then(r => r.json()).then(d => Array.isArray(d) && setRegistry(d)).catch(() => {})
    return () => clearInterval(timer)
  }, [])

  const run = async fn => {
    setBusy(true); setMessage('')
    try { await fn() } catch (e) { setMessage(e.message) }
    setBusy(false)
  }
  const account = accounts.find(a => a.id === accountId)
  const qr = account && registry.find(r => r.provider === account.provider && r.public_identifier === account.account_number)?.qr_url

  const start = () => run(async () => setIntent(await createDirectPaymentIntent({ provider: account.provider, amount, account_id: account.id })))
  const send = () => run(async () => {
    await submitDirectPayment({ intent_id: intent.id, txid, sender_number: sender, screenshot: shot || undefined })
    setIntent(null); setTxid(''); setShot(''); setMessage('Submitted. Status: pending review.'); await load()
  })

  return <main style={{ maxWidth: 640, margin: '0 auto', padding: 16, display: 'grid', gap: 14 }}>
    <h1>Send money</h1>
    <p role="status">{message}</p>
    <select style={box} value={accountId} onChange={e => { setAccountId(e.target.value); setIntent(null) }}>
      <option value="">Choose an account</option>
      {accounts.map(a => <option key={a.id} value={a.id}>{a.provider} {a.account_type} {a.account_number}</option>)}
    </select>
    {account && <div style={card}>
      <p style={{ fontSize: 24, margin: 0 }}><strong>{account.account_number}</strong></p>
      <p>{account.display_name}</p>
      <button style={primary} onClick={() => navigator.clipboard.writeText(account.account_number).then(() => setMessage('Number copied')).catch(() => setMessage('Copy failed. Select the number instead.'))}>Copy number</button>
      <p>{account.instructions}</p>
      {qr && <img src={qr} alt={`${account.provider} QR`} style={{ maxWidth: 240 }} />}
    </div>}
    <input style={box} type="number" min="1" placeholder="Amount (BDT)" value={amount} onChange={e => { setAmount(e.target.value); setIntent(null) }} />
    {!intent && <button style={primary} disabled={busy || !account || !(Number(amount) > 0)} onClick={start}>Continue</button>}
    {intent && <>
      <p>Send ৳{intent.amount} to the number above, then enter the TxID. Reference: {intent.expected_reference}</p>
      <label>Transaction ID (TxID)<input style={box} placeholder="TxID from the SMS or app" value={txid} onChange={e => setTxid(e.target.value)} /></label>
      <label>Your sending number<input style={box} inputMode="tel" placeholder="01XXXXXXXXX" value={sender} onChange={e => setSender(e.target.value)} /></label>
      <label>Payment screenshot (optional)<input style={box} type="file" accept="image/*" onChange={e => { const f = e.target.files[0]; setShot(''); if (f) run(async () => setShot(await shrink(f))) }} /></label>
      {shot && <img src={shot} alt="Screenshot preview" style={{ maxWidth: 200 }} />}
      <button style={primary} disabled={busy || txid.trim().length < 4} onClick={send}>Submit proof</button>
    </>}
    <h2>My payments</h2>
    {!history.length && <p>No payments yet.</p>}
    {history.map(h => <div key={h.id} style={card}>
      <strong>৳{h.amount} · {h.provider}</strong>
      <div>TxID: {h.txid || 'not submitted'}</div>
      <span style={badge(h.status)}>{statusName(h.status)}</span>
      {h.reason && <div>Reason: {h.reason}</div>}
      {['awaiting_payment', 'rejected'].includes(h.status) && <button style={primary} onClick={() => run(async () => { const i = await authenticatedRequest(`/api/v1/direct-payments/intents/${h.id}`); setIntent(i); setAccountId(i.account?.id || ''); setAmount(String(i.amount)); window.scrollTo(0, 0) })}>Add TxID</button>}
    </div>)}
  </main>
}
