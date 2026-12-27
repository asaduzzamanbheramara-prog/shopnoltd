import React, { useEffect, useRef } from 'react'
import { useLocation } from 'react-router-dom'

const ZONE = import.meta.env.VITE_AD_ZONE_ID
const HIDDEN = /^\/(admin|login|register|callback|checkout|wallet|payments|billing|transactions|invoices|subscriptions|exchange|connections|account)/i

export default function SponsoredSlot() {
  const { pathname, search } = useLocation()
  const box = useRef(null)
  const campaignLanding = new URLSearchParams(search).has('snt_campaign')
  const show = Boolean(ZONE) && !HIDDEN.test(pathname) && !campaignLanding

  useEffect(() => {
    const node = box.current
    if (!show || !node) return undefined
    const script = document.createElement('script')
    script.async = true
    script.src = 'https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/tag/' + encodeURIComponent(ZONE) + '.js'
    node.appendChild(script)
    return () => node.replaceChildren()
  }, [pathname, show])

  return show ? <div ref={box} style={{ textAlign: 'center', padding: 12 }} /> : null
}
