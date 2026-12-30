import test from 'node:test'
import assert from 'node:assert/strict'
import { adPlacementForPath } from '../src/lib/adPlacement.js'

test('maps supported public routes to their advertising placement', () => {
  assert.equal(adPlacementForPath('/'), 'home')
  assert.equal(adPlacementForPath('/services'), 'services')
  assert.equal(adPlacementForPath('/services/domains'), 'services')
  assert.equal(adPlacementForPath('/blog'), 'blog')
  assert.equal(adPlacementForPath('/blog/article-slug'), 'blog')
  assert.equal(adPlacementForPath('/feed'), 'feed')
  assert.equal(adPlacementForPath('/downloads'), 'downloads')
})

test('never permits third-party ads on sensitive account and transaction routes', () => {
  for (const path of [
    '/login', '/register', '/dashboard', '/admin', '/admin/advertising',
    '/wallet', '/transactions', '/checkout', '/payments', '/billing', '/account',
  ]) {
    assert.equal(adPlacementForPath(path), null, path)
  }
})

test('does not infer an advertising placement for unrelated routes', () => {
  assert.equal(adPlacementForPath('/pricing'), null)
  assert.equal(adPlacementForPath('/domain-registration'), null)
  assert.equal(adPlacementForPath('/ai'), null)
})

test('does not globally mount Google AdSense auto ads or Monetag vignette interstitials', async () => {
  const fs = await import('node:fs/promises')
  const main = await fs.readFile(new URL('../src/main.jsx', import.meta.url), 'utf8')
  const monetag = await fs.readFile(new URL('../src/components/MonetagPublisherAds.jsx', import.meta.url), 'utf8')
  assert.equal(main.includes('GoogleAdSenseLoader'), false)
  assert.equal(monetag.includes('vignette.min.js'), false)
  assert.equal(monetag.includes("format: 'vignette'"), false)
})
