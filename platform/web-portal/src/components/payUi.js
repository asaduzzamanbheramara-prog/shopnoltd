export const card = { background: '#fff', color: '#0f172a', border: '1px solid #e2e8f0', borderRadius: 14, padding: 16, boxShadow: '0 2px 8px rgba(15,23,42,.08)', display: 'grid', gap: 8 }
export const primary = { padding: '12px 16px', border: 0, borderRadius: 10, background: '#2563eb', color: '#fff', fontWeight: 600, cursor: 'pointer' }
const colors = { pending: '#b45309', verified: '#15803d', approved: '#15803d', rejected: '#b91c1c' }
export const statusName = s => ({ submitted: 'pending', verified: 'approved', awaiting_payment: 'waiting for proof' }[s] || s)
export const badge = s => ({ justifySelf: 'start', padding: '2px 10px', borderRadius: 99, fontSize: 13, color: '#fff', background: colors[statusName(s)] || '#475569' })
