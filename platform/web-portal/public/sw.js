const CACHE_NAME = 'shopnoltd-shell-v2'
const CACHE_PREFIX = 'shopnoltd-shell-'
const SHELL = ['/', '/index.html', '/manifest.webmanifest', '/logo.svg']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(async (cache) => {
        // A missing optional shell asset must not abort the entire SW install.
        await Promise.all(SHELL.map(async (path) => {
          try {
            const response = await fetch(path, { cache: 'reload' })
            if (response && response.ok) await cache.put(path, response)
          } catch {
            // Keep installing; navigation has a safe offline response below.
          }
        }))
      })
      .then(() => self.skipWaiting())
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys
          .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  )
})

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return
  const url = new URL(event.request.url)
  if (url.origin !== self.location.origin) return

  event.respondWith((async () => {
    let response

    // Network success is authoritative. Cache availability and writes are
    // best-effort so quota/storage failures never replace a valid response.
    try {
      response = await fetch(event.request)
    } catch {
      response = null
    }

    if (response) {
      if (response.ok) {
        const shouldCache = event.request.mode === 'navigate'
          ? true
          : url.pathname.startsWith('/assets/') ||
            url.pathname === '/manifest.webmanifest' ||
            url.pathname === '/logo.svg'

        if (shouldCache) {
          try {
            const cache = await caches.open(CACHE_NAME)
            await cache.put(
              event.request.mode === 'navigate' ? '/index.html' : event.request,
              response.clone()
            )
          } catch {
            // Return the successful network response even if caching fails.
          }
        }
      }
      return response
    }

    // Only consult Cache Storage after a network failure. Cache failures are
    // handled as a normal cache miss, preserving the guaranteed 503 fallback.
    try {
      const cache = await caches.open(CACHE_NAME)
      const cached = event.request.mode === 'navigate'
        ? await cache.match('/index.html')
        : await cache.match(event.request)
      if (cached) return cached
    } catch {
      // Cache Storage can be unavailable or blocked; use the fallback below.
    }

    return new Response(
      event.request.mode === 'navigate'
        ? 'Shopnoltd is offline and no cached app shell is available. Reconnect and reload.'
        : 'Shopnoltd resource is unavailable while offline.',
      {
        status: 503,
        statusText: 'Service Unavailable',
        headers: { 'Content-Type': 'text/plain; charset=utf-8' },
      }
    )
  })())
})
