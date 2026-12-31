import { useEffect, useRef } from 'react'
import { useAdvertisingConsent } from '../lib/useAdvertisingConsent'

// The publisher zone is scoped to the Feed route and loaded only after advertising consent.
// Keep the script inside its labelled slot so the provider can render the placement in context.
const PUBLISHER_TAG = 'https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/tag/6eba9c1c-ff9d-47c4-945b-14f703f5c1e7.js'

export default function TrafficPublisherPlacement() {
  const allowed = useAdvertisingConsent()
  const slotRef = useRef(null)

  useEffect(() => {
    const slot = slotRef.current
    if (!allowed || !slot) return undefined

    // Prevent duplicate execution if consent changes while the Feed remains mounted.
    if (slot.querySelector('script[data-shopnoltd-publisher-zone]')) return undefined

    const script = document.createElement('script')
    script.async = true
    script.src = PUBLISHER_TAG
    script.dataset.shopnoltdPublisherZone = 'main'
    script.onerror = () => {
      script.remove()
      const notice = slot.querySelector('[data-publisher-load-error]')
      if (notice) notice.hidden = false
    }
    slot.appendChild(script)

    return () => {
      script.remove()
      slot.replaceChildren()
    }
  }, [allowed])

  if (!allowed) return null

  return (
    <aside aria-label="Sponsored content" style={{ boxSizing: 'border-box', width: '100%', maxWidth: 900, margin: '16px auto', padding: 12, border: '1px solid #e2e8f0', borderRadius: 12, background: '#fff' }}>
      <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: '.07em', textTransform: 'uppercase', color: '#64748b', marginBottom: 8 }}>Sponsored</div>
      <div ref={slotRef} data-shopnoltd-publisher-slot="main" style={{ width: '100%', minHeight: 250, maxWidth: 600, margin: '0 auto', overflow: 'hidden' }}>
        <p data-publisher-load-error hidden role="status" style={{ color: '#64748b', fontSize: 13 }}>Sponsored placement is temporarily unavailable.</p>
      </div>
    </aside>
  )
}
