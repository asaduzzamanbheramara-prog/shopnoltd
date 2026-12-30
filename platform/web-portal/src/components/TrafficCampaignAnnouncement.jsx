import React, { useState } from 'react'
import { Link } from 'react-router-dom'

const DISMISS_KEY = 'shopno_traffic_campaign_invite_dismissed_v1'

export default function TrafficCampaignAnnouncement() {
  const [dismissed, setDismissed] = useState(() => {
    try { return localStorage.getItem(DISMISS_KEY) === '1' } catch { return false }
  })
  const [shareStatus, setShareStatus] = useState('')

  if (dismissed) return null

  function dismiss() {
    try { localStorage.setItem(DISMISS_KEY, '1') } catch {}
    setDismissed(true)
  }

  async function shareCampaign() {
    const shareUrl = new URL('/traffic', window.location.origin).toString()
    const shareData = {
      title: 'Shopnoltd Traffic Campaign',
      text: 'Discover Shopnoltd and explore the traffic campaign.',
      url: shareUrl,
    }
    try {
      if (typeof navigator !== 'undefined' && typeof navigator.share === 'function') {
        await navigator.share(shareData)
        setShareStatus('Thanks for sharing!')
        return
      }
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(shareUrl)
        setShareStatus('Campaign link copied. Share it with anyone.')
        return
      }
      setShareStatus(shareUrl)
    } catch (error) {
      if (error?.name !== 'AbortError') setShareStatus('You can share this link: ' + shareUrl)
    }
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
          Existing members, new members and visitors are welcome. Explore the campaign or share this public page—joining is voluntary.
        </span>
        {shareStatus && <span role="status" style={{ display: 'block', fontSize: 12, marginTop: 4, overflowWrap: 'anywhere' }}>{shareStatus}</span>}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <Link to="/traffic" style={{ color: '#075985', fontWeight: 750, textDecoration: 'underline' }}>Explore campaign</Link>
        <button type="button" onClick={shareCampaign} style={{
          border: '1px solid #7dd3fc', borderRadius: 7, background: 'white',
          color: '#075985', padding: '6px 10px', cursor: 'pointer', fontWeight: 650,
        }}>Share campaign</button>
        <button type="button" onClick={dismiss} aria-label="Dismiss campaign announcement" style={{
          border: '1px solid #7dd3fc', borderRadius: 7, background: 'white',
          color: '#075985', padding: '6px 10px', cursor: 'pointer',
        }}>Dismiss</button>
      </div>
    </aside>
  )
}
