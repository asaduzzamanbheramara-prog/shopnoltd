import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { tryRefresh } from '../lib/tokenRefresh'
import { useLocale, translate } from '../lib/i18n'
import {
  Activity, ArrowUpRight, Bot, BriefcaseBusiness, Building2, Cloud,
  Globe2, HardDrive, Mail, Megaphone, MonitorPlay, Network,
  RadioTower, Share2, ShieldCheck, Smartphone, Store, Workflow, RefreshCw, Play, Terminal,
} from 'lucide-react'

const panel = {
  border: '1px solid var(--border, #dbe3ed)',
  borderRadius: 16,
  padding: 18,
  background: 'var(--surface, #fff)',
  minWidth: 0,
}
const muted = { color: 'var(--text-secondary, #64748b)', fontSize: 13, lineHeight: 1.6 }
const pill = (tone = 'neutral') => ({
  display: 'inline-flex',
  alignItems: 'center',
  borderRadius: 999,
  padding: '4px 9px',
  fontSize: 11,
  fontWeight: 700,
  background: tone === 'ready' ? '#dcfce7' : tone === 'planned' ? '#fef3c7' : '#eef2f7',
  color: tone === 'ready' ? '#166534' : tone === 'planned' ? '#92400e' : '#475569',
})

const controls = [
  {
    title: 'Auto Country',
    icon: Globe2,
    to: '#auto-country',
    status: 'Egress setup required',
    tone: 'planned',
    description: 'Choose a country for authorized geo-availability checks and regional QA. A country selection does not create a foreign exit route by itself.',
  },
  {
    title: 'Auto IP',
    icon: Network,
    to: '#auto-ip',
    status: 'No verified IP profiles',
    tone: 'planned',
    description: 'Manage only user-authorized proxy or network profiles. Per-profile routing stays unavailable until a trusted egress worker and health checks are enrolled.',
  },
  {
    title: 'Auto Devices',
    icon: Smartphone,
    to: '/devices',
    status: 'Open device manager',
    tone: 'neutral',
    description: 'Register and manage your own Windows, Linux, macOS and supported Android devices. Remote capabilities depend on the installed agent and OS permissions.',
  },
  {
    title: 'Auto Browser',
    icon: MonitorPlay,
    to: '/automation/browser',
    status: 'Open browser workspace',
    tone: 'neutral',
    description: 'Connect your approved Chrome/Edge tabs to Shopno Agent, or use isolated Playwright as a fallback; every browser action requires approval.',
  },
]

const modules = [
  { title: 'AI & Agent Workspace', detail: 'AI tasks, model selection and browser-assisted work.', to: '/ai', icon: Bot },
  { title: 'Platform Directory', detail: 'Browse provider catalogue and each connector readiness state.', to: '/platforms', icon: Building2 },
  { title: 'Connected Accounts', detail: 'OAuth profiles, account ownership and granted capabilities.', to: '/connections', icon: ShieldCheck },
  { title: 'Work & Task Marketplace', detail: 'Discover work, create tasks and track submissions.', to: '/work', icon: BriefcaseBusiness },
  { title: 'Social & Blog', detail: 'Drafting and approved publishing workflows.', to: '/blog', icon: Share2 },
  { title: 'Advertising', detail: 'Publisher and advertiser controls with consent and policy gates.', to: '/ads', icon: Megaphone },
  { title: 'Affiliate & Offers', detail: 'Affiliate tools, offers and provider-dependent reporting.', to: '/affiliate', icon: Store },
  { title: 'Domains & Websites', detail: 'Website creation, free subdomain entitlement and paid domain flows.', to: '/domain-registration', icon: Globe2 },
  { title: 'Email & Communications', detail: 'Mailbox and supported messaging integrations.', to: '/connections', icon: Mail },
  { title: 'Payments & Orders', detail: 'Wallet, transactions and service checkout entry points.', to: '/wallet', icon: Activity },
  { title: 'OS, Software & USB', detail: 'Downloads and supported installation/recovery resources.', to: '/downloads', icon: HardDrive },
  { title: 'Android Cloud', detail: 'Check the current Android Cloud service listing and availability.', to: '/services', icon: Smartphone },
  { title: 'Cloud & Developer Tools', detail: 'Hosting, source control, CI/CD and infrastructure connectors.', to: '/platforms', icon: Cloud },
  { title: 'Workflow Integrations', detail: 'CRM, support, productivity, analytics, logistics and learning providers.', to: '/platforms', icon: Workflow },
]

function ActionCard({ item, locale }) {
  const Icon = item.icon
  return (
    <Link to={item.to} style={{ ...panel, color: 'inherit', textDecoration: 'none', display: 'flex', flexDirection: 'column', gap: 10, transition: 'border-color .15s ease' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', width: 40, height: 40, borderRadius: 12, background: '#eff6ff', color: '#1d4ed8' }}><Icon size={21} /></span>
        <ArrowUpRight size={18} color="#64748b" />
      </div>
      <strong style={{ fontSize: 17 }}>{translate(item.title, locale)}</strong>
      <span style={muted}>{translate(item.description, locale)}</span>
      <span style={{ ...pill(item.tone), alignSelf: 'flex-start' }}>{translate(item.status, locale)}</span>
    </Link>
  )
}


const DEVICE_API = 'https://devices.shopnoltd.dpdns.org'
const DIAGNOSTIC_OPERATIONS = [
  ['system.info', 'System information'],
  ['disk.status', 'Disk usage'],
  ['memory.status', 'Memory usage'],
  ['shopnoltd.health', 'Shopnoltd health checks'],
  ['remote-device.status', 'Remote-device health'],
  ['host.diagnostics', 'Windows + Ubuntu host resource audit (read-only)'],
]

async function deviceRequest(path, options = {}) {
  let token = localStorage.getItem('shopno_token')
  if (!token) throw new Error('প্রথমে Shopnoltd-এ sign in করুন।')
  const send = value => fetch(DEVICE_API + path, {
    ...options,
    headers: {
      Accept: 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {}),
      Authorization: 'Bearer ' + value,
    },
  })
  let response = await send(token)
  if (response.status === 401) {
    const refreshed = await tryRefresh()
    if (refreshed) response = await send(refreshed)
  }
  const raw = await response.text()
  let data = null
  try { data = raw ? JSON.parse(raw) : null } catch { data = raw }
  if (!response.ok) throw new Error(data?.detail || data?.message || ('Device API ' + response.status))
  return data
}

function BrowserCompatibility({ locale }) {
  const [profile, setProfile] = useState(null)
  useEffect(() => {
    const ua = navigator.userAgentData
    const agent = navigator.userAgent
    // Identify branded Chromium forks before Chrome: many also expose
    // Chromium through User-Agent Client Hints.
    const has = token => agent.includes(token)
    const browser = has('Edg/') || has('EdgA/') ? 'Microsoft Edge'
      : has('OPR/') ? 'Opera'
      : has('SamsungBrowser/') ? 'Samsung Internet'
      : has('YaBrowser/') ? 'Yandex Browser'
      : has('Vivaldi/') ? 'Vivaldi'
      : has('Brave/') ? 'Brave'
      : has('DuckDuckGo/') ? 'DuckDuckGo'
      : has('Firefox/') ? 'Firefox'
      : has('CriOS/') ? 'Chrome on iOS'
      : has('FxiOS/') ? 'Firefox on iOS'
      : has('Chrome/') ? 'Chrome / Chromium'
      : has('Safari/') ? 'Safari'
      : ua?.brands?.filter(x => !/Not.A.Brand/i.test(x.brand)).map(x => x.brand + ' ' + x.version).join(', ')
      || 'Other / privacy-masked'
    setProfile({
      browser,
      os: ua?.platform || navigator.userAgentData?.platform || navigator.platform || 'Not exposed by browser',
      language: navigator.language || 'Unknown',
      touch: navigator.maxTouchPoints > 0,
      secure: window.isSecureContext,
      serviceWorker: 'serviceWorker' in navigator,
      websocket: 'WebSocket' in window,
      webrtc: 'RTCPeerConnection' in window,
      clipboard: Boolean(navigator.clipboard?.readText),
      screen: window.screen ? window.screen.width + ' × ' + window.screen.height : 'Unavailable',
    })
  }, [])
  if (!profile) return null
  const items = [
    ['Secure context (HTTPS)', profile.secure],
    ['Service Worker', profile.serviceWorker],
    ['WebSocket', profile.websocket],
    ['WebRTC', profile.webrtc],
    ['Clipboard API (permission required)', profile.clipboard],
    ['Touch input', profile.touch],
  ]
  return (
    <section aria-label="Browser compatibility" style={{ ...panel, marginTop: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <Globe2 size={20} color="#1d4ed8" />
        <h3 style={{ margin: 0, fontSize: 18 }}>{translate('This browser · compatibility check', locale)}</h3>
        <span style={{ ...pill('ready'), marginLeft: 'auto' }}>Local check</span>
      </div>
      <p style={muted}>কোনো extension বা privileged access ছাড়াই বর্তমান browser-এর প্রকাশিত capability পরীক্ষা করা হয়েছে। এটি browser tab control বা remote access নয়।</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 8 }}>
        <div><strong>{translate('Browser', locale)}</strong><div style={muted}>{profile.browser}</div></div>
        <div><strong>{translate('Platform', locale)}</strong><div style={muted}>{profile.os}</div></div>
        <div><strong>{translate('Language', locale)}</strong><div style={muted}>{profile.language}</div></div>
        <div><strong>{translate('Screen', locale)}</strong><div style={muted}>{profile.screen}</div></div>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 7, marginTop: 12 }}>
        {items.map(([label, ok]) => <div key={label} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, padding: 8, border: '1px solid var(--border, #dbe3ed)', borderRadius: 8, fontSize: 12 }}><span>{translate(label, locale)}</span><strong style={{ color: ok ? '#15803d' : '#64748b' }}>{translate(ok ? 'Available' : 'Unavailable', locale)}</strong></div>)}
      </div>
    </section>
  )
}

function ComputerDiagnostics({ locale }) {
  const [devices, setDevices] = useState([])
  const [selected, setSelected] = useState('')
  const [operation, setOperation] = useState('system.info')
  const [job, setJob] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [refreshing, setRefreshing] = useState(false)

  const loadDevices = useCallback(async () => {
    setRefreshing(true)
    setError('')
    try {
      const rows = await deviceRequest('/api/devices')
      const eligible = (Array.isArray(rows) ? rows : []).filter(d =>
        d.executor_enabled && d.status === 'online' &&
        ['windows', 'linux', 'macos', 'android'].includes(String(d.platform || '').toLowerCase())
      )
      setDevices(eligible)
      setSelected(current => {
        if (eligible.some(d => d.id === current)) return current
        // Prefer a desktop host for host.diagnostics; Android is not a Windows/WSL host.
        const preferred = eligible.find(d => String(d.platform || '').toLowerCase() === 'windows')
          || eligible.find(d => String(d.platform || '').toLowerCase() === 'linux')
          || eligible.find(d => String(d.platform || '').toLowerCase() === 'macos')
          || eligible[0]
        return preferred?.id || ''
      })
      setNotice(eligible.length ? '' : 'কোনো enrolled ও online Windows/Linux/macOS/Android executor পাওয়া যায়নি। Devices থেকে agent pair করুন।')
    } catch (e) { setError(e.message) }
    finally { setRefreshing(false) }
  }, [])

  useEffect(() => { loadDevices() }, [loadDevices])

  async function runDiagnostic() {
    if (!selected || busy) return
    setBusy(true); setError(''); setNotice('অনুমোদিত read-only diagnostic job পাঠানো হচ্ছে…'); setJob(null)
    try {
      const created = await deviceRequest('/api/devices/' + encodeURIComponent(selected) + '/automation/jobs', {
        method: 'POST',
        body: JSON.stringify({ operation }),
      })
      if (!created?.job_id) throw new Error('API job ID ফেরত দেয়নি।')
      setJob({ status: created.status || 'queued', operation, result: null })
      setNotice('Device agent-এর ফলাফলের অপেক্ষায়…')
      let latest = null
      for (let attempt = 0; attempt < 25; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 1200))
        latest = await deviceRequest('/api/devices/' + encodeURIComponent(selected) + '/automation/jobs/' + encodeURIComponent(created.job_id))
        setJob(latest)
        if (['completed', 'failed', 'cancelled', 'expired'].includes(String(latest.status || '').toLowerCase())) break
      }
      if (latest && latest.status === 'completed') setNotice('Diagnostic সম্পন্ন হয়েছে।')
      else if (latest) setNotice('Job status: ' + (latest.status || 'unknown'))
    } catch (e) { setError(e.message); setNotice('') }
    finally { setBusy(false) }
  }

  const selectedDevice = devices.find(d => d.id === selected)
  const selectedPlatform = String(selectedDevice?.platform || '').toLowerCase()
  const supportsHostAudit = ['windows', 'linux', 'macos'].includes(selectedPlatform)
  useEffect(() => {
    if (!supportsHostAudit && operation === 'host.diagnostics') setOperation('system.info')
  }, [supportsHostAudit, operation])
  return (
    <section aria-label="Shopnoltd computer diagnostics" style={{ ...panel, marginTop: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <Terminal size={20} color="#15803d" />
        <h3 style={{ margin: 0, fontSize: 18 }}>Live read-only diagnostics</h3>
        <span style={{ ...pill(devices.length ? 'ready' : 'planned'), marginLeft: 'auto' }}>
          {devices.length ? devices.length + ' enrolled device(s) online' : 'No eligible agent online'}
        </span>
      </div>
      <p style={muted}>Shopnoltd-এর authenticated API দিয়ে নিজের account-এর enrolled device-এ সীমিত read-only checks চালান। কোনো arbitrary shell command, file edit বা process termination এখানে চালানো হয় না।</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 10 }}>
        <label style={{ display: 'grid', gap: 5, fontSize: 13, fontWeight: 700 }}>
          Device
          <select value={selected} onChange={e => setSelected(e.target.value)} disabled={!devices.length || busy} style={{ padding: 10, border: '1px solid var(--border, #cbd5e1)', borderRadius: 8, background: 'var(--surface, #fff)', color: 'inherit' }}>
            {devices.map(d => <option key={d.id} value={d.id}>{d.name || d.hostname || d.platform} · {d.platform}</option>)}
          </select>
        </label>
        <label style={{ display: 'grid', gap: 5, fontSize: 13, fontWeight: 700 }}>
          Read-only operation
          <select value={operation} onChange={e => setOperation(e.target.value)} disabled={busy} style={{ padding: 10, border: '1px solid var(--border, #cbd5e1)', borderRadius: 8, background: 'var(--surface, #fff)', color: 'inherit' }}>
            {DIAGNOSTIC_OPERATIONS.map(([value, label]) => <option key={value} value={value} disabled={value === 'host.diagnostics' && !supportsHostAudit}>{translate(value === 'host.diagnostics' && !supportsHostAudit ? label + ' — desktop host only' : label, locale)}</option>)}
          </select>
        </label>
      </div>
      {selectedDevice && <p style={{ ...muted, marginBottom: 0 }}>Selected: {selectedDevice.name || selectedDevice.hostname} · {selectedDevice.platform}</p>}
      {selectedDevice && !supportsHostAudit && <p role="status" style={{ ...muted, marginBottom: 0 }}>Windows + Ubuntu host resource audit Android device-এ চলে না। Windows অথবা Ubuntu/Linux enrolled device নির্বাচন করুন।</p>}
      <div style={{ display: 'flex', gap: 9, flexWrap: 'wrap', marginTop: 12 }}>
        <button type="button" onClick={runDiagnostic} disabled={!selected || busy} style={{ border: 0, borderRadius: 8, padding: '10px 14px', background: !selected || busy ? '#94a3b8' : '#15803d', color: '#fff', fontWeight: 750, cursor: !selected || busy ? 'not-allowed' : 'pointer', display: 'inline-flex', alignItems: 'center', gap: 7 }}>
          <Play size={15} /> {busy ? 'Running…' : 'Run diagnostic'}
        </button>
        <button type="button" onClick={loadDevices} disabled={refreshing || busy} style={{ border: '1px solid var(--border, #cbd5e1)', borderRadius: 8, padding: '10px 14px', background: 'transparent', color: 'inherit', fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 7 }}>
          <RefreshCw size={15} /> Refresh devices
        </button>
      </div>
      {notice && <p role="status" style={{ ...muted, marginBottom: 0 }}>{notice}</p>}
      {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13 }}>{error}</p>}
      {job && <div style={{ marginTop: 12, border: '1px solid var(--border, #dbe3ed)', borderRadius: 10, padding: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
          <strong>{job.operation || operation}</strong><span style={pill(job.status === 'completed' ? 'ready' : 'neutral')}>{job.status || 'queued'}</span>
        </div>
        {job.result && <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', maxHeight: 340, overflow: 'auto', padding: 12, borderRadius: 8, background: 'var(--surface-muted, #f8fafc)', fontSize: 12, marginBottom: 0 }}>{JSON.stringify(job.result, null, 2)}</pre>}
      </div>}
      <p style={{ ...muted, marginBottom: 0, marginTop: 12 }}>এই host audit Windows ও Ubuntu/WSL2-এর memory, disk, top-process এবং K3s node summary read-only ভাবে দেখায়। Arbitrary terminal commands, file edits, process termination এবং screen/input control এখনো বন্ধ—এগুলোর জন্য পৃথক sandbox, অনুমতি ও audit controls প্রয়োজন।</p>
    </section>
  )
}


export default function AutomationCenter() {
  const locale = useLocale()
  return (
    <main style={{ maxWidth: 1180, margin: '0 auto', padding: '28px 18px 56px', color: 'var(--text-primary, #172033)' }}>
      <header style={{ marginBottom: 22 }}>
        <p style={{ ...muted, fontWeight: 800, letterSpacing: '.1em', textTransform: 'uppercase' }}>Shopnoltd · Control Center</p>
        <h1 style={{ fontSize: 'clamp(28px, 4vw, 42px)', margin: '7px 0' }}>{translate('Shopnoltd AI Operator', locale)}</h1>
        <p style={{ ...muted, maxWidth: 820 }}>একটি Control Center থেকে Shopnoltd website, connected computers, browser sessions, cloud services এবং development operations পরিচালনার প্রবেশদ্বার। প্রতিটি সংযোগের প্রকৃত readiness আলাদা করে দেখানো হবে—শুধু link বা catalogue entry কোনো live control-এর প্রমাণ নয়।</p>
      </header>


      <section aria-label="Unified operator workspaces" style={{ marginBottom: 20 }}>
        <div style={{ ...panel, marginBottom: 12, background: 'linear-gradient(135deg, var(--surface, #fff), #eff6ff)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <Bot size={22} color="#1d4ed8" />
            <h2 style={{ margin: 0, fontSize: 21 }}>{translate('Unified Operator Workspaces', locale)}</h2>
            <span style={{ ...pill('planned'), marginLeft: 'auto' }}>Unified interface · connector-dependent execution</span>
          </div>
          <p style={{ ...muted, marginBottom: 0 }}>Website operations, desktop operations and cloud/developer operations are separate secured capabilities presented in one workspace. Actions run only through their authorized connector; sensitive or state-changing actions require approval.</p>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(235px, 1fr))', gap: 12 }}>
          <div style={panel}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}><Globe2 size={20} color="#1d4ed8" /><h3 style={{ margin: 0 }}>Website AI</h3></div>
            <p style={muted}>Shopnoltd website, dashboard, account services and authorized admin workflows.</p>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
              <Link to="/dashboard" style={{ fontWeight: 700 }}>Open dashboard →</Link>
              <Link to="/admin" style={{ fontWeight: 700 }}>Admin console →</Link>
            </div>
          </div>
          <div style={panel}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}><Smartphone size={20} color="#1d4ed8" /><h3 style={{ margin: 0 }}>Computer AI</h3></div>
            <p style={muted}>Device inventory and approved diagnostics use Shopnoltd Executor. Interactive desktop screen/input requires a separately enrolled remote-desktop agent.</p>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
              <Link to="/devices" style={{ fontWeight: 700 }}>Device Center →</Link>
              <a href="https://remote.shopnoltd.dpdns.org/" target="_blank" rel="noopener noreferrer" style={{ fontWeight: 700 }}>Remote Desktop →</a>
            </div>
          </div>
          <div style={panel}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}><Cloud size={20} color="#1d4ed8" /><h3 style={{ margin: 0 }}>Cloud AI</h3></div>
            <p style={muted}>Inspect approved Render services, Neon data services and Cloudflare routing through connected provider integrations.</p>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
              <Link to="/admin/infrastructure" style={{ fontWeight: 700 }}>Infrastructure →</Link>
              <Link to="/platforms" style={{ fontWeight: 700 }}>Connectors →</Link>
            </div>
          </div>
          <div style={panel}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}><Workflow size={20} color="#1d4ed8" /><h3 style={{ margin: 0 }}>Developer AI</h3></div>
            <p style={muted}>Repository, CI/CD, deployment and workflow operations through GitHub and approved developer connectors.</p>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
              <Link to="/platforms" style={{ fontWeight: 700 }}>Developer connectors →</Link>
              <a href="https://github.com/asaduzzamanbheramara-prog/shopnoltd" target="_blank" rel="noopener noreferrer" style={{ fontWeight: 700 }}>Shopnoltd GitHub →</a>
            </div>
          </div>
        </div>
        <div style={{ ...panel, marginTop: 12, background: 'linear-gradient(135deg, var(--surface, #fff), #f0fdf4)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <MonitorPlay size={20} color="#15803d" />
            <strong>Shopnoltd Computer Workspace</strong>
            <span style={{ ...pill('planned'), marginLeft: 'auto' }}>Shopnoltd-owned interface</span>
          </div>
          <p style={muted}>Windows ও Ubuntu/Linux কম্পিউটারের terminal, files, processes এবং remote desktop—সব Shopnoltd website-এর ভেতরেই থাকবে। Desktop Commander কোনো customer-facing website বা external destination নয়; প্রয়োজন হলে এটি শুধু internal connector/implementation reference হিসেবে ব্যবহৃত হবে।</p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, margin: '12px 0' }}>
            {[
              ['Terminal', 'Command sessions'],
              ['Files', 'Browse and transfer'],
              ['Processes', 'Inspect and manage'],
              ['Live Desktop', 'Screen, mouse and keyboard'],
            ].map(([title, detail]) => <div key={title} style={{ ...panel, padding: 12, background: 'var(--surface, #fff)' }}>
              <strong>{translate(title, locale)}</strong><span style={{ ...muted, display: 'block', marginTop: 4 }}>{translate(detail, locale)}</span>
              <span style={{ ...pill('planned'), marginTop: 8 }}>Agent/API integration required</span>
            </div>)}
          </div>
          <p style={muted}>Shopnoltd API ও enrolled device agents দিয়ে নিচে সীমিত live diagnostics চালানো যায়। Terminal, file operations ও remote screen/input আলাদা নিরাপত্তা-পরীক্ষা না হওয়া পর্যন্ত বন্ধ থাকবে।</p>
          <BrowserCompatibility locale={locale} />
        <ComputerDiagnostics locale={locale} />
          <Link to="/devices" style={{ display: 'inline-flex', marginTop: 4, fontWeight: 700 }}>Connect and manage Shopnoltd computers →</Link>
        </div>
      </section>

      <section aria-label="Automation controls" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 12 }}>
        {[...controls].sort((x,y)=>translate(x.title,locale).localeCompare(translate(y.title,locale),locale,{sensitivity:'base',numeric:true})).map(item => <ActionCard key={item.title} item={item} locale={locale} />)}
      </section>


      <section aria-label="Shopnoltd Agent browser extension" style={{ ...panel, marginTop: 18 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}><MonitorPlay size={20} /><h2 style={{ margin: 0, fontSize: 20 }}>Shopnoltd Agent Browser · Chrome / Edge</h2></div>
        <p style={{ ...muted, marginBottom: 8 }}>This is the browser-control extension for the AI Agent. It connects to the authenticated Agent API, works only in tabs opened by the Agent or tabs you explicitly attach, and checks site permission before reading or changing a page. Every Agent browser action asks for your approval.</p>
        <p style={{ ...muted, marginTop: 0 }}>Free · Chromium Manifest V3 · Optional site access · No host shell or filesystem access.</p>
        <ol style={{ ...muted, paddingLeft: 20 }}>
          <li>Open the extension source and download the repository files.</li>
          <li>In Chrome / Edge, open Extensions, enable Developer mode, and choose Load unpacked.</li>
          <li>Select the repository <code>browser-extension</code> folder.</li>
          <li>Open <Link to="/automation/browser">the Agent Browser workspace</Link> (or switch to Agent mode in <Link to="/ai">Shopnoltd AI</Link>), click Connect Chrome / Edge, then grant access to each site and attach only the tabs you want the Agent to use.</li>
        </ol>
        <a href="https://github.com/asaduzzamanbheramara-prog/shopnoltd/tree/main/browser-extension" target="_blank" rel="noopener noreferrer" style={{ color: '#0369a1', fontWeight: 700, fontSize: 13 }}>Open Shopnoltd Agent Browser source →</a>
        <p style={{ ...muted, fontSize: 12, marginBottom: 0 }}>The separate Browser Profile pairing on Devices is presence-only; it does not grant browser tab control.</p>
      </section>

      <section id="auto-country" style={{ ...panel, marginTop: 18, scrollMarginTop: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}><Globe2 size={20} /><h2 style={{ margin: 0, fontSize: 20 }}>Auto Country</h2></div>
        <p style={muted}>Country selection is intended for permitted regional QA, availability checks and user-authorized sessions. It must be backed by a verified worker with a matching region before traffic is routed.</p>
        <p style={pill('planned')}>Not active — country egress registry and enrolled regional workers are not verified</p>
        <p style={muted}>No fake visitors, ad impressions, ad clicks, artificial engagement or location-control bypass is provided.</p>
      </section>

      <section id="auto-ip" style={{ ...panel, marginTop: 12, scrollMarginTop: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}><Network size={20} /><h2 style={{ margin: 0, fontSize: 20 }}>Auto IP</h2></div>
        <p style={muted}>Per-user and per-profile network settings will use only endpoints the user owns or is authorized to use. IP health, region, expiry and ownership must be verified before a browser session can select that route.</p>
        <p style={pill('planned')}>Not active — no verified per-profile egress routing is available yet</p>
        <p style={muted}>Credentials and proxy secrets must remain in the encrypted credential store, never in browser storage, task history or logs.</p>
      </section>

      <section style={{ marginTop: 24 }}>
        <div style={{ display: 'flex', alignItems: 'end', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
          <div><h2 style={{ margin: 0, fontSize: 23 }}>{translate('Previous Shopnoltd tasks', locale)}</h2><p style={muted}>These links bring the earlier product work into one workspace. Provider-specific actions remain gated by connection, permission, payment and test readiness.</p></div>
          <Link to="/platforms" style={{ fontWeight: 700, fontSize: 13 }}>Browse provider catalogue →</Link>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(235px, 1fr))', gap: 12 }}>
          {[...modules].sort((x,y)=>translate(x.title,locale).localeCompare(translate(y.title,locale),locale,{sensitivity:'base',numeric:true})).map(item => {
            const Icon = item.icon
            return <Link key={item.title} to={item.to} style={{ ...panel, color: 'inherit', textDecoration: 'none', display: 'flex', gap: 12, alignItems: 'flex-start' }}>
              <Icon size={20} color="#2563eb" style={{ flex: '0 0 auto', marginTop: 2 }} />
              <span><strong>{translate(item.title, locale)}</strong><span style={{ ...muted, display: 'block', marginTop: 5 }}>{translate(item.detail, locale)}</span></span>
            </Link>
          })}
        </div>
      </section>

      <section style={{ ...panel, marginTop: 22 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}><RadioTower size={20} /><h2 style={{ margin: 0, fontSize: 20 }}>Approved Shopnoltd runtime</h2></div>
        <p style={muted}>Workloads stay on the approved Shopnoltd stack. The scheduler must verify identity, heartbeat, available capacity, network health and task compatibility before assigning work. Persistent data is not moved without a tested backup and restore plan.</p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 10, marginTop: 12 }}>
          <div style={{ ...panel, padding: 13 }}><strong>PC-1 · Main host</strong><p style={muted}>Primary self-hosted K3s node. Keep existing stateful workloads and persistent data here unless a verified migration plan is approved.</p></div>
          <div style={{ ...panel, padding: 13 }}><strong>Render · Stateless runtime</strong><p style={muted}>Use only for supported stateless web services and bounded jobs within the existing free-tier limits.</p></div>
          <div style={{ ...panel, padding: 13 }}><strong>Neon · Managed database</strong><p style={muted}>Use the existing Neon project for supported application data workloads; do not expose database credentials to the browser.</p></div>
          <div style={{ ...panel, padding: 13 }}><strong>Cloudflare + GitHub</strong><p style={muted}>Use the existing DNS, Tunnel, Pages/Workers and repository workflows for routing, frontend delivery and version-controlled deployment.</p></div>
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 14 }}>
          <Link to="/devices" style={{ fontWeight: 700 }}>Manage approved devices →</Link>
        </div>
      </section>
    </main>
  )
}
