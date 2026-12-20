import React, { useEffect } from 'react'
import {
  SUPPORTED_COUNTRIES,
  SUPPORTED_LOCALES,
  detectAndApplyRegionalPreferences,
  setLocale,
  setRegionalPreferences,
  useLocale,
  useRegionalPreferences,
} from '../lib/i18n'

export default function RegionalPreferences() {
  const locale = useLocale()
  const preferences = useRegionalPreferences()

  useEffect(() => {
    detectAndApplyRegionalPreferences().catch(() => {})
  }, [])

  return (
    <details style={{ position: 'relative', color: '#0f172a', flexShrink: 0 }}>
      <summary
        aria-label="Language and regional settings"
        title="Language, country, currency and time zone"
        style={{ cursor: 'pointer', listStyle: 'none', color: 'white', border: '1px solid rgba(255,255,255,.55)', borderRadius: 8, padding: '7px 10px', fontSize: 13, whiteSpace: 'nowrap' }}
      >
        {locale === 'bn' ? 'বাংলা' : '🌐 Region'} · {preferences.country}
      </summary>
      <section style={{ position: 'absolute', right: 0, top: 'calc(100% + 8px)', zIndex: 1200, width: 280, maxWidth: 'min(88vw, 320px)', padding: 14, border: '1px solid #cbd5e1', borderRadius: 12, background: 'white', boxShadow: '0 12px 32px rgba(15,23,42,.2)', display: 'grid', gap: 10 }}>
        <strong>Language & regional settings</strong>
        <label style={{ display: 'grid', gap: 4, fontSize: 13 }}>
          Language
          <select aria-label="Language" value={locale} onChange={event => setLocale(event.target.value)} style={selectStyle}>
            {SUPPORTED_LOCALES.map(item => <option key={item.code} value={item.code}>{item.label}</option>)}
          </select>
        </label>
        <label style={{ display: 'grid', gap: 4, fontSize: 13 }}>
          Country / region
          <select aria-label="Country or region" value={preferences.country} onChange={event => setRegionalPreferences({ country: event.target.value })} style={selectStyle}>
            {SUPPORTED_COUNTRIES.map(item => <option key={item.code} value={item.code}>{item.label} ({item.code})</option>)}
          </select>
        </label>
        <div style={{ fontSize: 12, lineHeight: 1.5, color: '#475569' }}>
          <div>Currency: <strong>{preferences.currency}</strong></div>
          <div>Time zone: <strong>{preferences.timezone}</strong></div>
          <div>Time zone is read from this device. Country is auto-detected where Cloudflare location data is available.</div>
        </div>
        <button type="button" onClick={() => detectAndApplyRegionalPreferences({ force: true })} style={{ ...selectStyle, cursor: 'pointer', fontWeight: 600 }}>
          Detect my region again
        </button>
      </section>
    </details>
  )
}

const selectStyle = {
  width: '100%',
  boxSizing: 'border-box',
  padding: '8px 9px',
  border: '1px solid #cbd5e1',
  borderRadius: 7,
  background: 'white',
  color: '#0f172a',
  font: 'inherit',
}
