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
