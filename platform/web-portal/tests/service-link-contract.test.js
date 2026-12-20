import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

test('every internal service-catalog link resolves to a route or copied static page', async () => {
  const [catalog, app] = await Promise.all([
    readFile(resolve(root, 'src/data/serviceCatalog.js'), 'utf8'),
    readFile(resolve(root, 'src/main.jsx'), 'utf8'),
  ])

  const routes = [...app.matchAll(/<Route path="([^"]+)"/g)].map((match) => match[1])
  const staticAssets = new Set(['/software-os-center.html', '/offline-recovery-guide.html'])
  const paths = [...catalog.matchAll(/['"]([^'"]+)['"]/g)]
    .map((match) => match[1])
    .filter((value) => value.startsWith('/'))
    .map((value) => value.split(/[?#]/, 1)[0])

  const isResolved = (path) => staticAssets.has(path) || routes.some((route) => {
    const expected = route.split('/')
    const actual = path.split('/')
    return expected.length === actual.length && expected.every((segment, index) =>
      segment.startsWith(':') || segment === actual[index],
    )
  })

  const missing = [...new Set(paths)].filter((path) => !isResolved(path))
  assert.deepEqual(missing, [], 'service-catalog links must not point to missing SPA routes')
})
