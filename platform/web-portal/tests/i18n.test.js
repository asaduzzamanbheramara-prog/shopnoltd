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
    'All your tools. One platform.',
    'Domains, data collection, business applications, communication, calling, social, live media, billing, payments, exchange, AI and developer tools in one Shopnoltd workspace.',
    'Explore services',
    'Register a domain',
    'Profiles & Interior',
    'Share professional background, business capability and the Shopno Interior Design & Decoration portfolio from two dedicated public profile links.',
    'Data Management & Research',
    'Statistics, databases, data management, survey systems, ETL, analysis and research experience.',
    'Business & Interior Design',
    'Shopno Interior Design & Decoration services for residential, corporate, retail and commercial spaces.',
    'View profile & CV',
    'View profile & portfolio',
    'Country',
    'A practical digital-services platform for people and businesses.',
    'Shopnoltd is designed to bring useful online services, professional profiles, marketplace activity, business tools, communication, and digital infrastructure into a single website. The goal is straightforward: make commonly used services easier to discover, understand, and use without hiding important conditions behind a login.',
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


test('regional preferences default to USA conventions and format dates in the selected zone', async () => {
  const { DEFAULT_REGIONAL_PREFERENCES, SUPPORTED_COUNTRIES, formatCurrency, formatDateTime } = await import('../src/lib/i18n.js')
  assert.equal(DEFAULT_REGIONAL_PREFERENCES.country, 'US')
  assert.equal(DEFAULT_REGIONAL_PREFERENCES.timezone, 'America/New_York')
  assert.equal(DEFAULT_REGIONAL_PREFERENCES.currency, 'USD')
  assert.ok(SUPPORTED_COUNTRIES.some(item => item.code === 'US'))
  assert.match(formatCurrency(12), /12/)
  assert.match(formatDateTime('2026-12-15T12:00:00Z'), /2026/)
})


test('regional preferences reject invalid time zones and unsupported currency codes', async () => {
  const { setRegionalPreferences, DEFAULT_REGIONAL_PREFERENCES } = await import('../src/lib/i18n.js')
  const invalid = setRegionalPreferences({ timezone: 'Not/A_Timezone', currency: 'ZZZ' })
  assert.equal(invalid.timezone, DEFAULT_REGIONAL_PREFERENCES.timezone)
  assert.equal(invalid.currency, DEFAULT_REGIONAL_PREFERENCES.currency)
})

test('changing country resets invalid overrides to that country defaults', async () => {
  const { setRegionalPreferences } = await import('../src/lib/i18n.js')
  const bangladesh = setRegionalPreferences({ country: 'BD', timezone: 'Invalid/Zone', currency: 'ZZZ' })
  assert.equal(bangladesh.country, 'BD')
  assert.equal(bangladesh.timezone, 'Asia/Dhaka')
  assert.equal(bangladesh.currency, 'BDT')
})

test('regional formatting follows both selected language and country', async () => {
  const { setLocale, setRegionalPreferences, getRegionalPreferences } = await import('../src/lib/i18n.js')
  const previousWindow = globalThis.window
  const values = new Map()
  globalThis.window = {
    localStorage: {
      getItem: key => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
    },
    dispatchEvent: () => {},
  }
  try {
    setLocale('bn')
    assert.equal(setRegionalPreferences({ country: 'BD' }).locale, 'bn-BD')
    assert.equal(getRegionalPreferences().locale, 'bn-BD')
    setLocale('en')
    assert.equal(getRegionalPreferences().locale, 'en-BD')
  } finally {
    if (previousWindow === undefined) delete globalThis.window
    else globalThis.window = previousWindow
  }
})

test('mobile navigation controls and locale selector accessible labels are translated', () => {
  assert.equal(translate('Open navigation menu', 'bn'), 'নেভিগেশন মেনু খুলুন')
  assert.equal(translate('Close navigation menu', 'bn'), 'নেভিগেশন মেনু বন্ধ করুন')
  assert.equal(translate('and', 'bn'), 'এবং')
  assert.equal(translate('and', 'en'), 'and')
})
