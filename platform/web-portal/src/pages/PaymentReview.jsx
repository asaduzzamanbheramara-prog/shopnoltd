import { useEffect, useState } from 'react'
import { authenticatedRequest } from '../lib/financialApi'

import { badge, card, primary, statusName } from '../components/payUi'

const box = { padding: 8, margin: 4, border: '2px solid #64748b', borderRadius: 6, background: '#fff', color: '#111' }
const BASE = '/api/v1/direct-payments'

export default function PaymentReview() {
  const [rows, setRows] = useState([])
  const [inputs, setInputs] = useState({})
  const [message, setMessage] = useState('')
  const [shots, setShots] = useState({})
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ provider: 'bkash', account_type: 'personal', account_number: '', verification_mode: 'manual' })

  const load = () => authenticatedRequest(`${BASE}/admin/submissions`).then(d => setRows(d.submissions)).catch(e => setMessage(e.message))
  const [onlyPending, setOnlyPending] = useState(true)
  useEffect(() => {
    load()
    const timer = setInterval(load, 15000)
    return () => clearInterval(timer)
  }, [])
  const pending = rows.filter(r => r.status === 'submitted').length

  const post = async (path, body, done) => {
    setBusy(true); setMessage('')
    try {
      await authenticatedRequest(BASE + path, { method: 'POST', body: JSON.stringify(body) })
      setMessage(done); await load()
    } catch (e) { setMessage(e.message) }
    setBusy(false)
  }
  const set = (id, key, value) => setInputs(v => ({ ...v, [id]: { ...v[id], [key]: value } }))
  const field = key => e => setForm({ ...form, [key]: e.target.value })

  return <main style={{ maxWidth: 800, margin: '0 auto', padding: 16, display: 'grid', gap: 12 }}>
    <h1>Payment review</h1>
    <p role="status">{message}</p>
    <details><summary>Add receiving account</summary>
      <select style={box} value={form.provider} onChange={field('provider')}><option>bkash</option><option>nagad</option><option>rocket</option></select>
      <select style={box} value={form.account_type} onChange={field('account_type')}><option>personal</option><option>agent</option><option>merchant</option></select>
      <input style={box} placeholder="Number" value={form.account_number} onChange={field('account_number')} />
      <button disabled={busy} onClick={() => post('/accounts', form, 'Account added')}>Add</button>
    </details>
    <p>Check your own bKash, Nagad or Rocket statement before approving.</p>
    <button style={primary} onClick={() => setOnlyPending(v => !v)}>{onlyPending ? `Pending (${pending}) · show all` : 'Showing all · show pending only'}</button>
    {onlyPending && !pending && <p>Nothing is waiting for review.</p>}
    {rows.filter(r => !onlyPending || r.status === 'submitted').map(r => {
      const i = inputs[r.id] || {}
      return <section key={r.id} style={card}>
        <div><strong>{r.txid}</strong> · {r.provider} · claimed ৳{r.amount_claimed} · expected ৳{r.expected_amount}</div>
        <div>From {r.sender_number || 'unknown'} to {r.receiver_number} · {r.created_at} UTC </div>
        <span style={badge(r.status)}>{statusName(r.status)}</span>
        {r.has_screenshot && !shots[r.id] && <button onClick={() => authenticatedRequest(`${BASE}/submissions/${r.id}/screenshot`).then(d => setShots(v => ({ ...v, [r.id]: d.screenshot }))).catch(e => setMessage(e.message))}>View screenshot</button>}
        {shots[r.id] && <img src={shots[r.id]} alt={`Proof for ${r.txid}`} style={{ display: 'block', maxWidth: '100%' }} />}
        {r.status === 'submitted' && <>
          <input style={box} type="number" placeholder="Amount on statement" value={i.amount || ''} onChange={e => set(r.id, 'amount', e.target.value)} />
          <input style={box} placeholder="Note or reason (8+ characters)" value={i.note || ''} onChange={e => set(r.id, 'note', e.target.value)} />
          <button disabled={busy || !i.amount || (i.note || '').trim().length < 8} onClick={() => window.confirm(`Credit ৳${i.amount} for ${r.txid}?`) && post(`/submissions/${r.id}/verify`, { amount: Number(i.amount), receiver_number: r.receiver_number, manual_review_reason: i.note }, 'Approved')}>Approve</button>
          <button disabled={busy || (i.note || '').trim().length < 8} onClick={() => post(`/submissions/${r.id}/reject`, { reason: i.note }, 'Rejected')}>Reject</button>
        </>}
        {r.verification_data?.reason && <div>Note: {r.verification_data.reason}</div>}
      </section>
    })}
  </main>
}
