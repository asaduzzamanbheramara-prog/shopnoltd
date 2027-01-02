import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'

const source = await readFile(new URL('../public/sw.js', import.meta.url), 'utf8')

function createWorker({
  fetchImpl = async () => { throw new Error('offline') },
  initialCaches = [],
  cacheOpenError = false,
  cachePutError = false,
} = {}) {
  const handlers = new Map()
  const stores = new Map(initialCaches.map((name) => [name, new Map()]))
  let skipWaitingCalled = false
  let clientsClaimed = false

  const caches = {
    async open(name) {
      if (cacheOpenError) throw new Error('Cache Storage unavailable')
      if (!stores.has(name)) stores.set(name, new Map())
      const store = stores.get(name)
      return {
        async put(key, value) {
          if (cachePutError) throw new Error('Quota exceeded')
          store.set(typeof key === 'string' ? key : key.url, value)
        },
        async match(key) { return store.get(typeof key === 'string' ? key : key.url) },
      }
    },
    async keys() { return [...stores.keys()] },
    async delete(name) { return stores.delete(name) },
  }

  const self = {
    location: { origin: 'https://shopnoltd.dpdns.org' },
    clients: { async claim() { clientsClaimed = true } },
    async skipWaiting() { skipWaitingCalled = true },
    addEventListener(type, handler) { handlers.set(type, handler) },
  }

  vm.runInNewContext(source, {
    self,
    caches,
    fetch: fetchImpl,
    URL,
    Response,
    Promise,
  })

  return {
    handlers,
    stores,
    get skipWaitingCalled() { return skipWaitingCalled },
    get clientsClaimed() { return clientsClaimed },
  }
}

async function dispatchFetch(worker, { path = '/dashboard', mode = 'navigate' } = {}) {
  let responsePromise
  worker.handlers.get('fetch')({
    request: {
      method: 'GET',
      url: `https://shopnoltd.dpdns.org${path}`,
      mode,
    },
    respondWith(promise) { responsePromise = promise },
  })
  assert.ok(responsePromise, 'same-origin GET should be handled')
  return responsePromise
}

test('offline navigation without a cached shell returns a valid 503 Response', async () => {
  const worker = createWorker()
  const response = await dispatchFetch(worker)
  assert.ok(response instanceof Response)
  assert.equal(response.status, 503)
  assert.match(await response.text(), /no cached app shell/i)
})

test('offline navigation serves the cached app shell', async () => {
  const worker = createWorker()
  const cache = new Map()
  worker.stores.set('shopnoltd-shell-v2', cache)
  cache.set('/index.html', new Response('<main>cached app</main>', { status: 200 }))

  const response = await dispatchFetch(worker)
  assert.equal(response.status, 200)
  assert.match(await response.text(), /cached app/)
})

test('a missing optional shell asset does not prevent service worker installation', async () => {
  const worker = createWorker()
  let installPromise
  worker.handlers.get('install')({ waitUntil(promise) { installPromise = promise } })
  await installPromise
  assert.equal(worker.skipWaitingCalled, true)
})

test('activation removes only old Shopnoltd shell caches', async () => {
  const worker = createWorker({
    initialCaches: ['shopnoltd-shell-v1', 'shopnoltd-shell-v2', 'another-app-cache'],
  })
  let activationPromise
  worker.handlers.get('activate')({ waitUntil(promise) { activationPromise = promise } })
  await activationPromise
  assert.deepEqual([...worker.stores.keys()].sort(), ['another-app-cache', 'shopnoltd-shell-v2'])
  assert.equal(worker.clientsClaimed, true)
})

test('a successful network response is returned when cache opening fails', async () => {
  const worker = createWorker({
    fetchImpl: async () => new Response('<main>online</main>', { status: 200 }),
    cacheOpenError: true,
  })
  const response = await dispatchFetch(worker)
  assert.equal(response.status, 200)
  assert.match(await response.text(), /online/)
})

test('a successful network response is returned when cache writing fails', async () => {
  const worker = createWorker({
    fetchImpl: async () => new Response('<main>online</main>', { status: 200 }),
    cachePutError: true,
  })
  const response = await dispatchFetch(worker)
  assert.equal(response.status, 200)
  assert.match(await response.text(), /online/)
})

test('cache opening failure during offline navigation returns a valid 503 Response', async () => {
  const worker = createWorker({ cacheOpenError: true })
  const response = await dispatchFetch(worker)
  assert.ok(response instanceof Response)
  assert.equal(response.status, 503)
  assert.match(await response.text(), /no cached app shell/i)
})
