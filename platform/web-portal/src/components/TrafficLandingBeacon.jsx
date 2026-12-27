import { useEffect } from 'react'

const API = 'https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic'

/**
 * Redeems a publisher's short-lived signed click token only after this
 * first-party destination page has loaded. Measurement is limited to visitors
 * who have opted into advertising measurement in Shopnoltd consent settings.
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

    let consent = null
    try { consent = JSON.parse(localStorage.getItem('shopno_consent_preferences') || 'null') } catch {}
    if (consent?.advertising !== true) {
      cleanUrl()
      return
    }

    const key = 'shopno_traffic_visit:' + campaign + ':' + token
    if (sessionStorage.getItem(key)) {
      cleanUrl()
      return
    }
    fetch(API + '/land/' + encodeURIComponent(campaign) + '?zone=' + encodeURIComponent(zone) + '&t=' + encodeURIComponent(token), {
      method: 'POST',
      mode: 'cors',
      credentials: 'omit',
      keepalive: true,
    }).then(response => {
      if (response.ok) {
        sessionStorage.setItem(key, '1')
        cleanUrl()
      }
    }).catch(() => {})
  }, [])

  return null
}
