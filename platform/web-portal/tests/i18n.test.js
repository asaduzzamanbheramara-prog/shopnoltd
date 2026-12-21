import test from 'node:test'
import assert from 'node:assert/strict'
import { SUPPORTED_LOCALES, sortByLocale, translate } from '../src/lib/i18n.js'

test('only shipped translation packs are exposed', () => {
  assert.deepEqual(SUPPORTED_LOCALES.map(item => item.code), ['en', 'bn'])
})

test('service sorting uses locale collation without mutating source arrays', () => {
  const items = [{ name: 'Telegram' }, { name: 'API' }, { name: 'Facebook' }]
  assert.deepEqual(sortByLocale(items, item => item.name, 'en').map(item => item.name), ['API', 'Facebook', 'Telegram'])
  assert.deepEqual(items.map(item => item.name), ['Telegram', 'API', 'Facebook'])
})

test('untranslated copy safely falls back to its source language', () => {
  assert.equal(translate('About', 'bn'), 'পরিচিতি')
  assert.equal(translate('Untranslated page title', 'bn'), 'Untranslated page title')
})

test('language switching translates known copy in both directions', () => {
  assert.equal(translate('Dashboard', 'bn'), 'ড্যাশবোর্ড')
  assert.equal(translate('ড্যাশবোর্ড', 'en'), 'Dashboard')
  assert.equal(translate('Untranslated page title', 'en'), 'Untranslated page title')
})

test('core public-page labels have Bangla translations', () => {
  for (const label of [
    'Sign in to Shopnoltd',
    'Create your Shopnoltd account',
    'Contact Shopnoltd',
    'Shopnoltd Downloads',
    'Shopnoltd Profiles',
    'Install on your device',
    'Community',
    'Saved articles',
    'Pricing',
    'Choose',
  ]) {
    assert.notEqual(translate(label, 'bn'), label, `missing Bangla translation: ${label}`)
  }
})

test('locale formatters use Intl and preserve explicit currency choice', async () => {
  const { formatDateTime, formatNumber, formatCurrency } = await import('../src/lib/i18n.js')
  assert.match(formatDateTime('2026-12-15T12:00:00Z', 'en'), /2026/)
  assert.notEqual(formatNumber(12345.6, 'bn'), formatNumber(12345.6, 'en'))
  assert.match(formatCurrency(12, 'USD', 'en'), /12/)
})


test('regional preferences default from the device region and format dates in the selected zone', async () => {
  const { DEFAULT_REGIONAL_PREFERENCES, SUPPORTED_COUNTRIES, formatCurrency, formatDateTime } = await import('../src/lib/i18n.js')
  assert.equal(DEFAULT_REGIONAL_PREFERENCES.timezone, Intl.DateTimeFormat().resolvedOptions().timeZone || 'America/New_York')
  assert.ok(SUPPORTED_COUNTRIES.some(item => item.code === DEFAULT_REGIONAL_PREFERENCES.country))
  assert.match(DEFAULT_REGIONAL_PREFERENCES.currency, /^[A-Z]{3}$/)
  assert.equal(DEFAULT_REGIONAL_PREFERENCES.locale, `en-${DEFAULT_REGIONAL_PREFERENCES.country}`)
  assert.ok(SUPPORTED_COUNTRIES.some(item => item.code === 'US'))
  assert.ok(SUPPORTED_COUNTRIES.some(item => item.code === 'IN'))
  assert.ok(SUPPORTED_COUNTRIES.some(item => item.code === 'GB'))
  assert.match(formatCurrency(12), /12/)
  assert.match(formatDateTime('2026-12-15T12:00:00Z'), /2026/)
})

test('partial regional updates preserve country and reject invalid Intl settings', async () => {
  const { getRegionalPreferences, setRegionalPreferences, formatCurrency } = await import('../src/lib/i18n.js')
  const previousWindow = globalThis.window
  const values = new Map()
  globalThis.window = {
    localStorage: {
      getItem: key => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
    },
    dispatchEvent: () => true,
  }
  try {
    assert.deepEqual(setRegionalPreferences({ country: 'BD' }), {
      country: 'BD', timezone: 'Asia/Dhaka', currency: 'BDT', locale: 'en-BD',
    })
    assert.deepEqual(setRegionalPreferences({ timezone: 'Asia/Kolkata' }), {
      country: 'BD', timezone: 'Asia/Kolkata', currency: 'BDT', locale: 'en-BD',
    })
    assert.deepEqual(setRegionalPreferences({ currency: 'AAA', timezone: 'Not/A_Timezone' }), {
      country: 'BD', timezone: 'Asia/Kolkata', currency: 'BDT', locale: 'en-BD',
    })
    assert.equal(getRegionalPreferences().country, 'BD')
    assert.doesNotThrow(() => formatCurrency(12))
  } finally {
    if (previousWindow === undefined) delete globalThis.window
    else globalThis.window = previousWindow
  }
})

test('IP country selects the automatic country currency while explicit settings remain editable', async () => {
  const { detectAndApplyRegionalPreferences, getRegionalPreferences, setRegionalPreferences } = await import('../src/lib/i18n.js')
  const previousWindow = globalThis.window
  const previousFetch = globalThis.fetch
  const values = new Map()
  globalThis.window = {
    localStorage: {
      getItem: key => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
    },
    dispatchEvent: () => true,
  }
  globalThis.fetch = async () => ({ ok: true, text: async () => 'loc=BD\nip=192.0.2.1\n' })
  try {
    const detected = await detectAndApplyRegionalPreferences()
    assert.equal(detected.country, 'BD')
    assert.equal(detected.currency, 'BDT')
    assert.equal(getRegionalPreferences().country, 'BD')
    const changed = setRegionalPreferences({ country: 'US', currency: 'USD', timezone: 'America/New_York', manualTimezone: true })
    assert.equal(changed.country, 'US')
    assert.equal(changed.currency, 'USD')
    assert.equal(changed.timezone, 'America/New_York')
    assert.equal(getRegionalPreferences().country, 'US')
  } finally {
    if (previousWindow === undefined) delete globalThis.window
    else globalThis.window = previousWindow
    globalThis.fetch = previousFetch
  }
})
