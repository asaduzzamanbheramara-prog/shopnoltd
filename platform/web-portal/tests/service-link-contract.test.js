import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const repositoryRoot = resolve(root, '../..')

test('every internal service-catalog link resolves to a route or copied static page', async () => {
  const [catalog, app, home, services, dashboard, automation] = await Promise.all([
    readFile(resolve(root, 'src/data/serviceCatalog.js'), 'utf8'),
    readFile(resolve(root, 'src/main.jsx'), 'utf8'),
    readFile(resolve(root, 'src/pages/Home.jsx'), 'utf8'),
    readFile(resolve(root, 'src/pages/Services.jsx'), 'utf8'),
    readFile(resolve(root, 'src/pages/Dashboard.jsx'), 'utf8'),
    readFile(resolve(root, 'src/pages/AutomationCenter.jsx'), 'utf8'),
  ])

  assert.doesNotMatch(automation, /https:\/\/remote\.shopnoltd\.dpdns\.org/, 'Automation Center must not link to the retired remote UI host')
  assert.match(automation, /https:\/\/devices\.shopnoltd\.dpdns\.org/, 'Automation Center must link to the verified device UI host')
  assert.match(services, /const CardLink = internal \? Link : 'a'/, 'Services must use client-side routing for internal links')
  assert.match(services, /const navigationProps = internal \? \{ to: service\.url \}/, 'Services must preserve internal destinations')
  assert.match(dashboard, /const CardLink = isInternal \? Link : 'a'/, 'Dashboard must use client-side routing for internal links')
  assert.match(dashboard, /const navigationProps = isInternal \? \{ to: service\.url \}/, 'Dashboard must preserve internal destinations')

  for (const [name, source] of [['Home', home], ['Services', services], ['Dashboard', dashboard]]) {
    assert.match(source, /from ['"]\.\.\/data\/serviceCatalog['"]/, name + ' must use the shared service catalog')
    if (name === 'Home') assert.match(source, /(?:href|to)=\{service\.url\}/, name + ' must navigate using the catalog URL')
  }

  const routes = [...app.matchAll(/<Route path="([^"]+)"/g)].map((match) => match[1])
  const staticAssets = new Set(['/software-os-center.html', '/offline-recovery-guide.html'])
  const paths = [...catalog.matchAll(/['"]\/[^'"]*['"]/g)]
    .map((match) => match[0].slice(1, -1))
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

test('every external service-catalog link maps to its own public root ingress', async () => {
  const catalog = await readFile(resolve(root, 'src/data/serviceCatalog.js'), 'utf8')
  const ingressByHost = new Map([
    ['kobo.shopnoltd.dpdns.org', 'k8s/services/kobotoolbox/ingress.yaml'],
    ['chat.shopnoltd.dpdns.org', 'k8s/services/chatwoot/ingress.yaml'],
    ['webmail.shopnoltd.dpdns.org', 'k8s/services/mail/roundcube-ingress.yaml'],
    ['api.shopnoltd.dpdns.org', 'k8s/services/api-service/ingress.yaml'],
    ['n8n.shopnoltd.dpdns.org', 'k8s/services/n8n/ingress.yaml'],
    ['enketo.shopnoltd.dpdns.org', 'k8s/services/enketo/ingress.yaml'],
    ['chatwoot.shopnoltd.dpdns.org', 'k8s/services/chatwoot/ingress.yaml'],
    ['devices.shopnoltd.dpdns.org', 'k8s/services/remote-device/ui-ingress.yaml'],
    ['admin-portal.shopnoltd.dpdns.org', 'k8s/services/admin-portal/ingress.yaml'],
    ['argocd.shopnoltd.dpdns.org', 'k8s/services/argocd/ingress.yaml'],
  ])
  const hosts = [...new Set([...catalog.matchAll(/https:\/\/([^/'"\s]+)/g)].map((match) => match[1]))]

  for (const host of hosts) {
    const ingressPath = ingressByHost.get(host)
    assert.ok(ingressPath, 'External service host ' + host + ' has no verified UI ingress mapping')
    const ingress = (await readFile(resolve(repositoryRoot, ingressPath), 'utf8')).replace(/\r\n/g, '\n')
    const escapedHost = host.replace(/\./g, '\\.')
    const rule = ingress.match(new RegExp('(?:^|\\n)    - host: ' + escapedHost + '\\n([\\s\\S]*?)(?=\\n    - host: |$)'))
    assert.ok(rule, host + ' must have an explicit ingress rule')
    assert.match(rule[1], /- path: \/\s+pathType: Prefix[\s\S]*?backend:/, host + ' must route its own root path to a service')
  }
})
