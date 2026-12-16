import React from 'react'
import { SUPPORTED_LOCALES, SUPPORTED_COUNTRIES, useLocale, setLocale, useRegionalPreferences, setRegionalPreferences, translate } from '../lib/i18n'

const controlStyle = {
  color: '#0f172a',
  background: '#fff',
  border: '1px solid rgba(15,23,42,.25)',
  borderRadius: 6,
  padding: '6px 8px',
  font: 'inherit',
  fontSize: 13,
  maxWidth: '100%',
}

export default function LocaleControls() {
  const locale = useLocale()
  const preferences = useRegionalPreferences()
  return (
    <div aria-label={`${translate('Language', locale)} ${translate('and', locale)} ${translate('Country', locale)}`} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6, padding: '4px 0' }}>
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, color: 'white', fontSize: 12 }}>
        <span>{translate('Language', locale)}</span>
        <select aria-label={translate('Language', locale)} value={locale} onChange={event => setLocale(event.target.value)} style={controlStyle}>
          {SUPPORTED_LOCALES.map(item => <option key={item.code} value={item.code}>{item.label}</option>)}
        </select>
      </label>
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, color: 'white', fontSize: 12 }}>
        <span>{translate('Country', locale)}</span>
        <select aria-label={translate('Country', locale)} value={preferences.country} onChange={event => setRegionalPreferences({ country: event.target.value })} style={controlStyle}>
          {SUPPORTED_COUNTRIES.map(item => <option key={item.code} value={item.code}>{locale === 'bn' && item.code === 'US' ? 'যুক্তরাষ্ট্র' : locale === 'bn' && item.code === 'BD' ? 'বাংলাদেশ' : item.label}</option>)}
        </select>
      </label>
    </div>
  )
}
