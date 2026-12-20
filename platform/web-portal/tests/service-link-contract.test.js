import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

test('every internal service-catalog link resolves to a route or copied static page', async () => {
  const [catalog, app, staticCopy] = await Promise.all([
    readFile(resolve(root, 'src/data/serviceCatalog.js'), 'utf8'),
    readFile(resolve(root, 'src/main.jsx'), 'utf8'),
    readFile(resolve(root, 'scripts/copy-shopnoltd-static-assets.mjs'), 'utf8'),
  ])

  const routes = [...app.matchAll(/<Route\\s+path="([^"]+)"/g)].map((match) => match[1])
  const staticAssets = new Set([...staticCopy.matchAll(/'([^']+\\.html)'/g)].map((match) => '/' + match[1]))
  const paths = [...catalog.matchAll(/['"]((?:\\/)[^'"]*)['"]/g)]
    .map((match) => match[1].split(/[?#]/, 1)[0])
    .filter(Boolean)

  const isResolved = (path) => staticAssets.has(path) || routes.some((route) => {
    const pattern = '^' + route.replace(/[.*+?^\\\\$()|[\\]{}]/g, '\\\\$&').replace(/:[^/]+/g, '[^/]+') + '$'
    return new RegExp(pattern).test(path)
  })

  const missing = [...new Set(paths)].filter((path) => !isResolved(path))
  assert.deepEqual(missing, [], 'service-catalog links must not point to missing SPA routes')
})
