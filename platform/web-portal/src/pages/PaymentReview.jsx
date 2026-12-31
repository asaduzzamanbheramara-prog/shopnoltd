import { useEffect, useState } from 'react'
import { authenticatedRequest } from '../lib/financialApi'

const BASE = '/api/v1/direct-payments'

export default function PaymentReview() {
  const [rows, setRows] = useState([])
  const [inputs, setInputs] = useState({})
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ provider: 'bkash', account_type: 'personal', account_number: '', verification_mode: 'manual' })

  const load = () => authenticatedRequest(`${BASE}/admin/submissions`).then(d => setRows(d.submissions)).catch(e => setMessage(e.message))
  useEffect(() => { load() }, [])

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
      <select value={form.provider} onChange={field('provider')}><option>bkash</option><option>nagad</option><option>rocket</option></select>
      <select value={form.account_type} onChange={field('account_type')}><option>personal</option><option>agent</option><option>merchant</option></select>
      <input placeholder="Number" value={form.account_number} onChange={field('account_number')} />
      <button disabled={busy} onClick={() => post('/accounts', form, 'Account added')}>Add</button>
    </details>
    <p>Check your own bKash, Nagad or Rocket statement before approving.</p>
    {rows.map(r => {
      const i = inputs[r.id] || {}
      return <section key={r.id} style={{ borderTop: '1px solid #ccc', paddingTop: 8 }}>
        <div><strong>{r.txid}</strong> · {r.provider} · claimed ৳{r.amount_claimed} · expected ৳{r.expected_amount}</div>
        <div>From {r.sender_number || 'unknown'} to {r.receiver_number} · {r.created_at} UTC · <strong>{r.status === 'submitted' ? 'pending' : r.status}</strong></div>
        {r.status === 'submitted' && <>
          <input type="number" placeholder="Amount on statement" value={i.amount || ''} onChange={e => set(r.id, 'amount', e.target.value)} />
          <input placeholder="Note or reason (8+ characters)" value={i.note || ''} onChange={e => set(r.id, 'note', e.target.value)} />
          <button disabled={busy || !i.amount || (i.note || '').trim().length < 8} onClick={() => window.confirm(`Credit ৳${i.amount} for ${r.txid}?`) && post(`/submissions/${r.id}/verify`, { amount: Number(i.amount), receiver_number: r.receiver_number, manual_review_reason: i.note }, 'Approved')}>Approve</button>
          <button disabled={busy || (i.note || '').trim().length < 8} onClick={() => post(`/submissions/${r.id}/reject`, { reason: i.note }, 'Rejected')}>Reject</button>
        </>}
        {r.verification_data?.reason && <div>Note: {r.verification_data.reason}</div>}
      </section>
    })}
  </main>
}
