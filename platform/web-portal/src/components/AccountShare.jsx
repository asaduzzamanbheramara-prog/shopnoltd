import { useRef, useState } from 'react'
import { QRCodeCanvas } from 'qrcode.react'

const LABELS = { name: 'Name', email_id: 'Email Id', mobile_number: 'Mobile Number', account_number: 'Account Number', account_name: 'Account Name', branch_name: 'Branch Name', routing_number: 'Routing Number', swift_code: 'SWIFT Code' }
const button = { border: '1px solid #cbd5e1', background: 'white', borderRadius: 8, padding: '8px 11px', cursor: 'pointer' }

function accountText(account) {
  return [
    account.account_label,
    account.provider,
    account.currency,
    account.display_name,
    account.public_identifier,
    ...Object.entries(account.details || {}).filter(([key, value]) => LABELS[key] && value).map(([key, value]) => `${LABELS[key]}: ${value}`),
    account.payment_url,
  ].filter(Boolean).join('\n')
}

// Full details, QR code, Share and Copy for one payment account.
// An uploaded provider QR is used when present; otherwise the QR holds the details as text.
export default function AccountShare({ account }) {
  const box = useRef(null)
  const [status, setStatus] = useState('')
  const text = accountText(account)

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setStatus('Details copied.')
    } catch {
      setStatus('Could not copy on this browser.')
    }
  }

  async function qrFile() {
    try {
      let blob
      if (account.qr_url) {
        const response = await fetch(account.qr_url)
        if (!response.ok) return null
        blob = await response.blob()
      } else {
        const canvas = box.current?.querySelector('canvas')
        blob = canvas && await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
      }
      if (!blob?.type.startsWith('image/')) return null
      return new File([blob], `payment-qr.${blob.type.split('/')[1]}`, { type: blob.type })
    } catch {
      return null
    }
  }

  async function share() {
    if (!navigator.share) return copy()
    try {
      const file = await qrFile()
      const data = { title: account.account_label, text: account.qr_url && !file ? `${text}\nQR: ${account.qr_url}` : text }
      if (file && navigator.canShare?.({ files: [file] })) data.files = [file]
      await navigator.share(data)
    } catch (err) {
      if (err?.name !== 'AbortError') setStatus('Could not share. Use Copy details.')
    }
  }

  return <div style={{ marginTop: 14, display: 'grid', gap: 10, justifyItems: 'start' }}>
    <dl style={{ margin: 0 }}>{Object.entries(account.details || {}).filter(([key, value]) => LABELS[key] && value).map(([key, value]) => <div key={key} style={{ marginBottom: 6 }}><dt style={{ fontSize: 12, color: '#64748b' }}>{LABELS[key]}</dt><dd style={{ margin: 0, overflowWrap: 'anywhere' }}>{value}</dd></div>)}</dl>
    <div ref={box} style={{ background: 'white', padding: 8 }}>
      {account.qr_url
        ? <img src={account.qr_url} alt={`${account.account_label} QR code`} loading="lazy" style={{ width: 180, height: 180, objectFit: 'contain' }} />
        : <QRCodeCanvas value={text.slice(0, 800)} size={180} />}
    </div>
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      <button type="button" onClick={share} style={button}>Share</button>
      <button type="button" onClick={copy} style={button}>Copy details</button>
    </div>
    <span role="status" style={{ fontSize: 12 }}>{status}</span>
  </div>
}
