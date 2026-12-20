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

test('rejects PC-1 tunnels, localhost, IP literals and cluster-local hosts', () => {
  for (const value of [
    'https://api.shopnoltd.dpdns.org',
    'https://abc.trycloudflare.com',
    'https://localhost',
    'https://127.0.0.1',
    'https://10.0.0.4',
    'https://192.168.1.20',
    'https://172.20.0.2',
    'https://100.64.0.1',
    'https://203.0.113.10',
    'https://8.8.8.8',
    'https://2130706433',
    'https://0177.0.0.1',
    'https://[::1]',
    'https://[fc00::1]',
    'https://[fd12::1]',
    'https://[fe80::1]',
    'https://[::ffff:127.0.0.1]',
    'https://service.svc.cluster.local',
  ]) assert.throws(() => normalizeApiOrigin(value))
})

test('rejects malformed, single-label and non-DNS hostnames', () => {
  for (const value of [
    'https://api..example.com',
    'https://-api.example.com',
    'https://api_.example.com',
    'https://internal-api',
    'https://api.example.com.',
  ]) assert.throws(() => normalizeApiOrigin(value), /public DNS hostname/)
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
