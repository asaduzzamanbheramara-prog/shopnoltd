import { useEffect } from 'react'

const API = 'https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic'
const VISITOR_KEY = 'shopno_traffic_visitor_id_v1'

/**
 * Redeems a signed publisher click only after the destination page loads and
 * the visitor has explicitly enabled Shopnoltd advertising measurement.
 */
export default function TrafficLandingBeacon() {
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const campaign = params.get('snt_campaign')
    const zone = params.get('snt_zone')
    const token = params.get('snt_visit')
    if (!campaign || !zone || !token) return

    const cleanUrl = () => {
      params.delete('snt_campaign')
      params.delete('snt_zone')
      params.delete('snt_visit')
      const query = params.toString()
      window.history.replaceState(window.history.state, '', window.location.pathname + (query ? '?' + query : '') + window.location.hash)
    }

    let sending = false
    let finished = false
    const attempt = async () => {
      if (sending || finished) return
      let consent = null
      try { consent = JSON.parse(localStorage.getItem('shopno_consent_preferences') || 'null') } catch {}
      // Keep the signed token while the consent dialog is open. A saved reject
      // choice removes it; an explicit advertising opt-in allows measurement.
      if (consent === null) return
      if (consent?.advertising !== true) {
        finished = true
        cleanUrl()
        return
      }

      let visitorId = ''
      try {
        visitorId = localStorage.getItem(VISITOR_KEY) || ''
        if (!visitorId) {
          visitorId = crypto.randomUUID()
          localStorage.setItem(VISITOR_KEY, visitorId)
        }
      } catch {
        try { visitorId = crypto.randomUUID() } catch { return }
      }

      sending = true
      try {
        const response = await fetch(API + '/land/' + encodeURIComponent(campaign) + '?zone=' + encodeURIComponent(zone) + '&t=' + encodeURIComponent(token), {
          method: 'POST',
          mode: 'cors',
          credentials: 'omit',
          keepalive: true,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ visitor_id: visitorId }),
        })
        if (response.ok || [400, 403, 409].includes(response.status)) {
          finished = true
          cleanUrl()
        }
      } catch {
        // Retain the token so a reload can retry after a transient network error.
      } finally {
        sending = false
      }
    }

    attempt()
    window.addEventListener('shopno:consent-updated', attempt)
    return () => window.removeEventListener('shopno:consent-updated', attempt)
  }, [])

  return null
}
