import test from 'node:test'
import assert from 'node:assert/strict'
import { normalizeApiOrigin } from '../scripts/api-origin.mjs'

test('normalizes the canonical API origin and optional v1 suffix', () => {
  assert.equal(normalizeApiOrigin('https://api.example.com/'), 'https://api.example.com')
  assert.equal(normalizeApiOrigin('https://api.example.com/api/v1/'), 'https://api.example.com')
})

test('rejects the legacy Payment Platform host', () => {
  assert.throws(() => normalizeApiOrigin('https://shopnoltd.onrender.com'), /legacy Payment Platform/)
})

test('rejects insecure, malformed, credentialed and path-based origins', () => {
  for (const value of [
    'http://api.example.com',
    'not-a-url',
    'https://user:pass@api.example.com',
    'https://api.example.com/private/path',
    'https://api.example.com?tenant=1',
  ]) assert.throws(() => normalizeApiOrigin(value))
})

test('allows an empty origin only when explicitly optional', () => {
  assert.equal(normalizeApiOrigin('', { required: false }), '')
  assert.throws(() => normalizeApiOrigin(''))
})
