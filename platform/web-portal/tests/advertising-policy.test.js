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

test('mounts only the consent- and server-policy-gated AdSense loader, not automatic ad formats', async () => {
  const fs = await import('node:fs/promises')
  const main = await fs.readFile(new URL('../src/main.jsx', import.meta.url), 'utf8')
  const adsense = await fs.readFile(new URL('../src/components/GoogleAdSenseLoader.jsx', import.meta.url), 'utf8')
  const policy = await fs.readFile(new URL('../src/lib/useExternalAdPolicy.js', import.meta.url), 'utf8')
  const monetag = await fs.readFile(new URL('../src/components/MonetagPublisherAds.jsx', import.meta.url), 'utf8')

  assert.match(main, /import GoogleAdSenseLoader from ['"]\.\/components\/GoogleAdSenseLoader['"]/)
  assert.match(main, /<ConsentManager\s*\/>\s*<GoogleAdSenseLoader\s*\/>/)
  assert.match(adsense, /useAdvertisingConsent/)
  assert.match(adsense, /useExternalAdPolicy\(['"]adsense['"]\)/)
  assert.match(adsense, /if \(!allowed\)/)
  assert.match(adsense, /existing\?\.remove\(\)/)
  assert.match(adsense, /googlesyndication\.com\/pagead\/js\/adsbygoogle\.js/)
  assert.match(policy, /adPlacementForPath\(location\.pathname\)/)
  assert.match(policy, /policy\?\.enabled === true/)
  assert.match(policy, /policy\?\.networks\?\.\[network\] === true/)
  assert.equal(adsense.includes('data-ad-client'), false)
  assert.equal(monetag.includes('vignette.min.js'), false)
  assert.equal(monetag.includes("format: 'vignette'"), false)
})
