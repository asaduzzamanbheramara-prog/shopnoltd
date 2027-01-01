import React, { useEffect, useState } from 'react'
import {
  SUPPORTED_COUNTRIES,
  SUPPORTED_CURRENCIES,
  SUPPORTED_LOCALES,
  SUPPORTED_TIMEZONES,
  detectAndApplyRegionalPreferences,
  setLocale,
  setRegionalPreferences,
  useLocale,
  useRegionalPreferences,
} from '../lib/i18n'

export default function RegionalPreferences() {
  const locale = useLocale()
  const preferences = useRegionalPreferences()
  const [isMobile, setIsMobile] = useState(() => typeof window !== 'undefined' && window.matchMedia('(max-width: 760px)').matches)

  useEffect(() => {
    const media = window.matchMedia('(max-width: 760px)')
    const update = () => setIsMobile(media.matches)
    update()
    media.addEventListener?.('change', update)
    return () => media.removeEventListener?.('change', update)
  }, [])

  return (
    <details style={{ position: 'relative', color: '#0f172a', flexShrink: 0, minWidth: 0 }}>
      <summary
        aria-label="Language and regional settings"
        title="Language, country, currency and time zone"
        style={{ cursor: 'pointer', listStyle: 'none', color: 'white', border: '1px solid rgba(255,255,255,.55)', borderRadius: 8, padding: '8px 9px', fontSize: 13, whiteSpace: 'nowrap', minHeight: 40, boxSizing: 'border-box', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 4 }}
      >
        <span aria-hidden="true">🌐</span>
        <span>{locale === 'bn' ? 'বাংলা' : 'Region'}</span>
        <span>· {preferences.country}</span>
      </summary>
      <section
        aria-label="Language and regional settings panel"
        style={{
          position: isMobile ? 'fixed' : 'absolute',
          ...(isMobile
            ? { top: 'calc(env(safe-area-inset-top, 0px) + 72px)', left: 12, right: 12, width: 'auto', maxWidth: 'none', maxHeight: 'calc(100dvh - 88px)' }
            : { left: 0, right: 'auto', top: 'calc(100% + 8px)', width: 'min(320px, calc(100vw - 24px))', maxWidth: 'calc(100vw - 24px)', maxHeight: 'min(75vh, 620px)' }),
          zIndex: 1300,
          overflowY: 'auto',
          overscrollBehavior: 'contain',
          WebkitOverflowScrolling: 'touch',
          padding: 16,
          paddingBottom: 'max(16px, env(safe-area-inset-bottom, 0px))',
          border: '1px solid #cbd5e1',
          borderRadius: 12,
          background: 'white',
          boxShadow: '0 12px 32px rgba(15,23,42,.28)',
          display: 'grid',
          gap: 12,
          boxSizing: 'border-box',
        }}
      >
        <strong style={{ fontSize: 16, lineHeight: 1.35 }}>Language & regional settings</strong>
        <label style={labelStyle}>
          Language
          <select aria-label="Language" value={locale} onChange={event => setLocale(event.target.value)} style={selectStyle}>
            {SUPPORTED_LOCALES.map(item => <option key={item.code} value={item.code}>{item.label}</option>)}
          </select>
        </label>
        <label style={labelStyle}>
          Country / region
          <select aria-label="Country or region" value={preferences.country} onChange={event => setRegionalPreferences({ country: event.target.value })} style={selectStyle}>
            {SUPPORTED_COUNTRIES.map(item => <option key={item.code} value={item.code}>{item.label} ({item.code})</option>)}
          </select>
        </label>
        <label style={labelStyle}>
          Display currency
          <select aria-label="Display currency" value={preferences.currency} onChange={event => setRegionalPreferences({ currency: event.target.value })} style={selectStyle}>
            {SUPPORTED_CURRENCIES.map(currency => <option key={currency} value={currency}>{currency}</option>)}
          </select>
        </label>
        <label style={labelStyle}>
          Time zone
          <select aria-label="Time zone" value={preferences.timezone} onChange={event => setRegionalPreferences({ timezone: event.target.value, manualTimezone: true })} style={selectStyle}>
            {SUPPORTED_TIMEZONES.map(zone => <option key={zone} value={zone}>{zone}</option>)}
          </select>
        </label>
        <small style={{ color: '#475569', lineHeight: 1.5 }}>
          Shopnoltd is a worldwide platform. United States / USD / English / Eastern Time are neutral initial defaults only; they do not identify or restrict your location. Choose any supported country, display currency, time zone and language. Changing country selects its mapped currency and, where a country time-zone default is available, its time zone; you can override either setting. These preferences are saved in this browser and affect regional presentation only. They do not change wallet balances, payment settlement currency, AI billing currency or convert money. Use “Detect my region again” only when you want to replace your saved country using your device time zone, Cloudflare country signal and browser language.
        </small>
        <button type="button" onClick={() => detectAndApplyRegionalPreferences({ force: true })} style={{ ...selectStyle, cursor: 'pointer', fontWeight: 600, background: '#eff6ff', borderColor: '#93c5fd' }}>
          Detect my region again
        </button>
      </section>
    </details>
  )
}

const labelStyle = { display: 'grid', gap: 6, fontSize: 14, lineHeight: 1.35, minWidth: 0 }
const selectStyle = {
  width: '100%',
  minWidth: 0,
  minHeight: 44,
  boxSizing: 'border-box',
  padding: '10px 11px',
  border: '1px solid #cbd5e1',
  borderRadius: 8,
  background: 'white',
  color: '#0f172a',
  font: 'inherit',
  fontSize: 14,
}
