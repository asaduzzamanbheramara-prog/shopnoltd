import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const scriptDirectory = dirname(fileURLToPath(import.meta.url))
const sourceHtml = await readFile(resolve(scriptDirectory, '../index.html'), 'utf8')
const outputDirectory = resolve(scriptDirectory, '../dist')

const routes = {
  '/login': {
    title: 'Sign in to Shopnoltd',
    description: 'Sign in securely to your Shopnoltd account.',
    body: `
      <main class="auth-fallback" role="main" aria-labelledby="auth-title">
        <h1 id="auth-title">Sign in to Shopnoltd</h1>
        <p>This is the Shopnoltd sign-in page. Your browser must support JavaScript and secure browser storage to complete sign-in.</p>
        <section role="status" aria-live="polite">
          <h2>Sign-in controls could not be loaded</h2>
          <p>If this message remains visible, update your browser or open this exact address on a current phone, tablet, or computer browser:</p>
          <p><a href="https://shopnoltd.dpdns.org/login">https://shopnoltd.dpdns.org/login</a></p>
          <p>Do not enter your password into an unexpected page. Shopnoltd authentication is handled by its secure sign-in service.</p>
        </section>
        <p><a href="https://shopnoltd.dpdns.org/">Return to Shopnoltd home</a></p>
      </main>`,
  },
  '/register': {
    title: 'Create a Shopnoltd account',
    description: 'Create your Shopnoltd account securely.',
    body: `
      <main class="auth-fallback" role="main" aria-labelledby="auth-title">
        <h1 id="auth-title">Create a Shopnoltd account</h1>
        <p>The account registration interface is loading. If this message remains visible, this browser cannot run the registration application.</p>
        <p>Open <a href="https://shopnoltd.dpdns.org/register">Shopnoltd registration</a> in a current browser on a phone, tablet, or computer.</p>
        <p><a href="/login">Already have an account? Sign in</a></p>
      </main>`,
  },
  '/callback': {
    title: 'Completing Shopnoltd sign-in',
    description: 'Completing your secure Shopnoltd sign-in.',
    body: `
      <main class="auth-fallback" role="main" aria-labelledby="auth-title">
        <h1 id="auth-title">Completing sign-in</h1>
        <p>Your authentication response has returned to Shopnoltd, but this browser has not loaded the secure callback application.</p>
        <p>For your security, do not refresh repeatedly or share this address. Return to <a href="/login">Shopnoltd sign-in</a> and complete the process in the same browser tab, or use a current browser.</p>
      </main>`,
  },
}

function escapeHtml(value) {
  return value.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}

for (const [path, route] of Object.entries(routes)) {
  let html = sourceHtml
  html = html.replace(/<title>[\s\S]*?<\/title>/i, '<title>' + escapeHtml(route.title) + '</title>')
  html = html.replace(/<meta\s+name="description"[\s\S]*?\/>/i, '<meta name="description" content="' + escapeHtml(route.description) + '" />')
  html = html.replace(/<link\s+rel="canonical"[^>]*\/>/i, '<link rel="canonical" href="https://shopnoltd.dpdns.org' + path + '" />')
  html = html.replace('<div id="root"></div>', '<div id="root">' + route.body + '</div>')
  html = html.replace('</head>', `<style>
    .auth-fallback{max-width:560px;width:calc(100% - 32px);margin:clamp(24px,8vh,64px) auto;padding:clamp(20px,5vw,32px);box-sizing:border-box;border:1px solid #dbeafe;border-radius:16px;background:#fff;color:#0f172a;font:16px/1.55 Arial,Helvetica,sans-serif}
    .auth-fallback h1{font-size:clamp(24px,5vw,32px);line-height:1.2;margin:0 0 16px}
    .auth-fallback h2{font-size:19px;margin:20px 0 8px}
    .auth-fallback p{margin:12px 0}
    .auth-fallback a{color:#0369a1;text-decoration:underline;overflow-wrap:anywhere}
  </style></head>`)
  const relativePath = path.slice(1) + '/index.html'
  const destination = resolve(outputDirectory, relativePath)
  await mkdir(dirname(destination), { recursive: true })
  await writeFile(destination, html, 'utf8')
}

console.log('Generated dedicated no-JavaScript-safe HTML fallbacks for /login, /register, and /callback.')
