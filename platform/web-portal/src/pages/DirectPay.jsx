import { useEffect, useState } from 'react'
import { authenticatedRequest, createDirectPaymentIntent, getDirectPaymentAccounts, submitDirectPayment } from '../lib/financialApi'

export default function DirectPay() {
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
    fetch(`${import.meta.env.VITE_PAYMENT_API_URL || 'https://payment-service.shopnoltd.dpdns.org'}/api/v1/payment-accounts/public`).then(r => r.json()).then(d => Array.isArray(d) && setRegistry(d)).catch(() => {})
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
    await submitDirectPayment({ intent_id: intent.id, txid, sender_number: sender })
    setIntent(null); setTxid(''); setMessage('Submitted. Status: pending review.'); await load()
  })

  return <main style={{ maxWidth: 640, margin: '0 auto', padding: 16, display: 'grid', gap: 12 }}>
    <h1>Send money</h1>
    <p role="status">{message}</p>
    <select value={accountId} onChange={e => { setAccountId(e.target.value); setIntent(null) }}>
      <option value="">Choose an account</option>
      {accounts.map(a => <option key={a.id} value={a.id}>{a.provider} {a.account_type} {a.account_number}</option>)}
    </select>
    {account && <div>
      <p><strong>{account.account_number}</strong> {account.display_name}</p>
      <p>{account.instructions}</p>
      {qr && <img src={qr} alt={`${account.provider} QR`} style={{ maxWidth: 240 }} />}
    </div>}
    <input type="number" min="1" placeholder="Amount (BDT)" value={amount} onChange={e => { setAmount(e.target.value); setIntent(null) }} />
    {!intent && <button disabled={busy || !account || !(Number(amount) > 0)} onClick={start}>Continue</button>}
    {intent && <>
      <p>Send ৳{intent.amount} to the number above, then enter the TxID. Reference: {intent.expected_reference}</p>
      <input placeholder="TxID" value={txid} onChange={e => setTxid(e.target.value)} />
      <input placeholder="Your sending number" value={sender} onChange={e => setSender(e.target.value)} />
      <button disabled={busy || txid.trim().length < 4} onClick={send}>Submit proof</button>
    </>}
    <h2>My payments</h2>
    {history.map(h => <div key={h.id}>
      ৳{h.amount} · {h.provider} · {h.txid || 'no TxID'} · <strong>{h.status === 'submitted' ? 'pending' : h.status}</strong>
      {h.reason && <div>Reason: {h.reason}</div>}
      {['awaiting_payment', 'rejected'].includes(h.status) && <button onClick={() => { setIntent(h); setAccountId(''); setAmount(String(h.amount)) }}>Add TxID</button>}
    </div>)}
  </main>
}
