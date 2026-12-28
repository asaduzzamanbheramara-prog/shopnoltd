import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { useAdvertisingConsent } from '../lib/useAdvertisingConsent'
import { useExternalAdPolicy } from '../lib/useExternalAdPolicy'

// Monetag publisher zones supplied for the verified Shopnoltd apex domain.
// Load each approved format at most once per document, and only after consent
// and the exact-host/public-placement policy have both passed.
const ZONES = [
  { id: '12129960', src: 'https://nap5k.com/tag.min.js', format: 'in-page-push' },
  { id: '12288239', src: 'https://n6wxm.com/vignette.min.js', format: 'vignette' },
]

const EXCLUDED = /^\/(admin|login|register|callback|checkout|wallet|payments|billing|transactions|invoices|subscriptions|exchange|connections|account|dashboard)(?:\/|$)/i
const ALLOWED = /^\/(?:$|services(?:\/|$)|blog(?:\/|$)|downloads(?:\/|$))/

export default function MonetagPublisherAds() {
  const { pathname } = useLocation()
  const consentAllowed = useAdvertisingConsent()
  const policyAllowed = useExternalAdPolicy('monetag')

  useEffect(() => {
    const path = pathname.replace(/\/+$/, '') || '/'
    if (!consentAllowed || !policyAllowed || EXCLUDED.test(path) || !ALLOWED.test(path)) return

    if (!window.__shopnoltdMonetagZones) window.__shopnoltdMonetagZones = new Set()
    for (const zone of ZONES) {
      if (window.__shopnoltdMonetagZones.has(zone.id)) continue
      const script = document.createElement('script')
      script.dataset.zone = zone.id
      script.dataset.shopnoltdMonetag = zone.format
      script.src = zone.src
      script.async = true
      script.setAttribute('data-cfasync', 'false')
      script.onerror = () => {
        window.__shopnoltdMonetagZones.delete(zone.id)
        script.remove()
      }
      window.__shopnoltdMonetagZones.add(zone.id)
      document.head.appendChild(script)
    }
  }, [pathname, consentAllowed, policyAllowed])

  return null
}
