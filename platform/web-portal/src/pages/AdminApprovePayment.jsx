import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'

const API = 'https://payment-service.shopnoltd.dpdns.org/api/v1/admin'

async function call(path, method = 'GET') {
  const res = await fetch(API + path, {
    method,
    headers: { Authorization: `Bearer ${localStorage.getItem('shopno_token')}` },
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(`${res.status}: ${data.detail || 'Request failed'}`)
  return data
}

export default function AdminApprovePayment() {
  const { txId } = useParams()
  const [tx, setTx] = useState(null)
  const [message, setMessage] = useState('Loading…')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    call('/pending')
      .then((list) => {
        const found = list.find((t) => t.id === txId)
        setTx(found || null)
        setMessage(found ? '' : 'This transaction is not pending.')
      })
      .catch((e) => setMessage(e.message))
  }, [txId])

  async function decide(action) {
    if (!window.confirm(`${action.toUpperCase()} ${tx.type} of ${tx.amount} ${tx.currency}?`)) return
    setBusy(true)
    try {
      await call(`/${action}/${encodeURIComponent(txId)}`, 'POST')
      setTx(null)
      setMessage(action === 'approve' ? 'Approved.' : 'Rejected.')
    } catch (e) {
      setMessage(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main style={{ maxWidth: 520, margin: '40px auto', padding: 16 }}>
      <h1>Payment approval</h1>
      {message && <p>{message}</p>}
      {tx && (
        <>
          <p>ID: {tx.id}</p>
          <p>Type: {tx.type} ({tx.method})</p>
          <p>Amount: {tx.amount} {tx.currency}</p>
          <p>Created: {tx.created_at}</p>
          <p><strong>Approve only after you have confirmed the money was received.</strong></p>
          <button disabled={busy} onClick={() => decide('approve')}>Approve</button>{' '}
          <button disabled={busy} onClick={() => decide('reject')}>Reject</button>
        </>
      )}
    </main>
  )
}
