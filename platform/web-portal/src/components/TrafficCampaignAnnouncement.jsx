import React, { useState } from 'react'
import { Link } from 'react-router-dom'

const DISMISS_KEY = 'shopno_traffic_campaign_invite_dismissed_v1'

export default function TrafficCampaignAnnouncement() {
  const [dismissed, setDismissed] = useState(() => {
    try { return localStorage.getItem(DISMISS_KEY) === '1' } catch { return false }
  })

  if (dismissed) return null

  function dismiss() {
    try { localStorage.setItem(DISMISS_KEY, '1') } catch {}
    setDismissed(true)
  }

  return (
    <aside aria-label="Shopnoltd traffic campaign invitation" style={{
      position: 'relative', zIndex: 20, display: 'flex', alignItems: 'center',
      justifyContent: 'space-between', flexWrap: 'wrap', gap: 12,
      padding: '12px clamp(14px, 3vw, 24px)', color: '#0c4a6e',
      background: '#e0f2fe', borderBottom: '1px solid #7dd3fc',
    }}>
      <div style={{ minWidth: 0, flex: '1 1 260px' }}>
        <strong>Shopnoltd Traffic Campaign</strong>
        <span style={{ display: 'block', fontSize: 13, marginTop: 3 }}>
          Discover Shopnoltd, share it with others, and join voluntarily. Existing members, new members and visitors are welcome.
        </span>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <Link to="/traffic" style={{ color: '#075985', fontWeight: 750, textDecoration: 'underline' }}>Explore campaign</Link>
        <Link to="/referrals" style={{ color: '#075985', fontWeight: 650, textDecoration: 'underline' }}>Share & refer</Link>
        <button type="button" onClick={dismiss} aria-label="Dismiss campaign announcement" style={{
          border: '1px solid #7dd3fc', borderRadius: 7, background: 'white',
          color: '#075985', padding: '6px 10px', cursor: 'pointer',
        }}>Dismiss</button>
      </div>
    </aside>
  )
}
