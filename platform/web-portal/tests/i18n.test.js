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
