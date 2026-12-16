import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw, Monitor, Plus, Trash2, Copy, ShieldCheck, ExternalLink } from 'lucide-react'
import { tryRefresh } from '../lib/tokenRefresh'
import { isPlatformAdmin } from '../lib/jwt'

const API = 'https://devices.shopnoltd.dpdns.org'
const shell = { maxWidth: 1180, margin: '0 auto', padding: '28px 16px 80px', fontFamily: 'system-ui, sans-serif', color: '#172033' }
const card = { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, padding: 18, marginBottom: 14 }
const button = { display: 'inline-flex', alignItems: 'center', gap: 7, border: 0, borderRadius: 8, padding: '9px 12px', background: '#0f172a', color: '#fff', cursor: 'pointer', fontWeight: 650 }
const input = { padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, minWidth: 0, font: 'inherit' }

const AGENT_RAW = 'https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/main/platform/remote-device/executor'
function windowsAutoConnectCommand(deviceId) {
  return "$u='" + AGENT_RAW + "/install-windows.ps1';$p=Join-Path $env:TEMP 'shopnoltd-device-install.ps1';Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile $p;& $p -DeviceId '" + deviceId + "' -GatewayUrl 'https://devices.shopnoltd.dpdns.org'"
}
function linuxAutoConnectCommand(deviceId) {
  return "d=\"$HOME/shopnoltd-device-installer\"; mkdir -p \"$d\" && curl -fsSL '" + AGENT_RAW + "/agent.py' -o \"$d/agent.py\" && curl -fsSL '" + AGENT_RAW + "/install-wsl.sh' -o \"$d/install-wsl.sh\" && chmod 700 \"$d/install-wsl.sh\" && bash \"$d/install-wsl.sh\" '" + deviceId + "' 'https://devices.shopnoltd.dpdns.org'"
}
function androidAutoConnectCommand(deviceId) {
  return "curl -fsSL '" + AGENT_RAW + "/install-termux.sh' -o \"$HOME/shopnoltd-device-install.sh\" && bash \"$HOME/shopnoltd-device-install.sh\" '" + deviceId + "' 'https://devices.shopnoltd.dpdns.org'"
}
function macosAutoConnectCommand(deviceId) {
  return "d=\\\"$HOME/shopnoltd-device-installer\\\"; mkdir -p \\\"$d\\\" && curl -fsSL '" + AGENT_RAW + "/install-macos.sh' -o \\\"$d/install-macos.sh\\\" && chmod 700 \\\"$d/install-macos.sh\\\" && bash \\\"$d/install-macos.sh\\\" '" + deviceId + "' 'https://devices.shopnoltd.dpdns.org'"
}

async function request(path, options = {}) {
  let token = localStorage.getItem('shopno_token')
  if (!token) throw new Error('Please sign in to your Shopnoltd account.')
  const send = (value) => fetch(API + path, {
    ...options,
    headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}), Authorization: `Bearer ${value}` },
  })
  let response = await send(token)
  if (response.status === 401) {
    const refreshed = await tryRefresh()
    if (refreshed) response = await send(refreshed)
  }
  const text = await response.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!response.ok) throw new Error(data?.detail || data?.message || `Device service returned ${response.status}`)
  return data
}

function DeviceCard({ device, admin, onDelete, onShare, onAutoConnect, onBrowserPair, onBrowserRevoke, onConnect, onRunDiagnostic }) {
  const [busy, setBusy] = useState(false)
  const [diagnosticBusy, setDiagnosticBusy] = useState(false)
  const [diagnosticOperation, setDiagnosticOperation] = useState('system.info')
  const [diagnosticResult, setDiagnosticResult] = useState(null)
  const platform = String(device.platform || '').toLowerCase()
  const mobile = ['android', 'ios', 'termux'].includes(platform)
  const supported = ['windows', 'linux', 'macos', 'android', 'termux'].includes(platform)
  const browserProfileOnly = platform === 'browser'
  const desktopExecutorOnline = ['windows', 'linux', 'macos'].includes(platform) && device.executor_enabled && device.status === 'online'
  const canRunDiagnostics = desktopExecutorOnline && (!device.shared_access || admin)
  return <article style={card}>
    <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', flexWrap: 'wrap' }}>
      <Monitor size={22} color="#0369a1" />
      <div style={{ flex: 1, minWidth: 180 }}>
        <h2 style={{ margin: 0, fontSize: 18 }}>{device.name || 'Unnamed device'}</h2>
        <div style={{ color: '#64748b', fontSize: 13, marginTop: 4 }}>{browserProfileOnly ? 'Browser profile · session: ' + (device.browser_session_status || 'not paired') : <>{device.platform || 'Unknown platform'} · Executor: {device.executor_enabled ? (device.status === 'online' ? 'online · heartbeat fresh' : 'offline · heartbeat stale') : 'not enrolled'}</>}</div>
      </div>
      <span style={{ borderRadius: 20, padding: '4px 9px', background: device.executor_enabled && device.status === 'online' ? '#dcfce7' : '#f1f5f9', color: '#334155', fontSize: 12 }}>{browserProfileOnly ? (device.browser_session_status === 'connected' ? 'Browser connected' : device.browser_session_status === 'offline' ? 'Browser offline' : device.browser_session_status === 'pairing' ? 'Pairing pending' : 'Profile only') : device.executor_enabled ? (device.status === 'online' ? 'Executor online' : 'Executor offline') : 'Pairing required'}</span>
    </div>
    <dl style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 9, margin: '16px 0', fontSize: 13 }}>
      <div><dt style={{ color: '#64748b' }}>Device ID</dt><dd style={{ margin: '3px 0', overflowWrap: 'anywhere' }}>{device.id}</dd></div>
      {admin && <div><dt style={{ color: '#64748b' }}>Owner subject</dt><dd style={{ margin: '3px 0', overflowWrap: 'anywhere' }}>{device.owner_id || 'Unavailable'}</dd></div>}
      <div><dt style={{ color: '#64748b' }}>Hostname</dt><dd style={{ margin: '3px 0' }}>{device.hostname || 'Not reported'}</dd></div>
      <div><dt style={{ color: '#64748b' }}>Live screen</dt><dd style={{ margin: '3px 0' }}>{browserProfileOnly ? 'Not implemented for browser profiles' : mobile ? 'Not implemented for this mobile agent' : device.meshcentral_node_id ? 'MeshCentral linked; open session to verify live stream' : 'Unavailable · MeshCentral agent not linked'}</dd></div>
      <div><dt style={{ color: '#64748b' }}>Automation</dt><dd style={{ margin: '3px 0' }}>{canRunDiagnostics ? 'Read-only diagnostics available' : 'Not ready · owner/admin and enrolled online desktop agent required'}</dd></div>
    </dl>
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      {!admin && !device.shared_access && browserProfileOnly && <button type="button" style={button} disabled={busy} onClick={async () => { setBusy(true); try { await onBrowserPair(device) } finally { setBusy(false) } }}>Pair Browser Extension</button>}
      {!admin && !device.shared_access && browserProfileOnly && device.browser_session_status !== 'not_paired' && <button type="button" style={{ ...button, background: '#b91c1c' }} disabled={busy} onClick={async () => { setBusy(true); try { await onBrowserRevoke(device) } finally { setBusy(false) } }}>Revoke Browser Session</button>}
      {!admin && !device.shared_access && !device.executor_enabled && supported && <button type="button" style={button} disabled={busy} onClick={async () => { setBusy(true); try { await onAutoConnect(device) } finally { setBusy(false) } }}>Auto Connect</button>}
      {!admin && !device.shared_access && !device.executor_enabled && !supported && <span style={{ color: '#64748b', fontSize: 12, alignSelf: 'center' }}>{platform === 'ios' ? 'iOS background agent is not supported' : platform === 'browser' ? 'Browser profiles use a separate extension presence session; no host or tab control is granted.' : 'No native agent is available for this platform'}</span>}
      {!admin && !device.shared_access && <button type="button" style={{ ...button, background: '#334155' }} onClick={() => onShare(device)}>Share device</button>}
      {device.meshcentral_node_id && !mobile && !browserProfileOnly && <button type="button" style={{ ...button, background: '#0369a1' }} onClick={() => onConnect(device)}><ExternalLink size={15}/> Open Live Screen (MeshCentral)</button>}
      {canRunDiagnostics && <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
        <select aria-label={'Approved diagnostic for ' + (device.name || 'device')} value={diagnosticOperation} onChange={event => setDiagnosticOperation(event.target.value)} style={{ ...input, padding: '8px 9px' }}>
          <option value="system.info">System information</option><option value="memory.status">Memory status</option><option value="disk.status">Disk status</option><option value="shopnoltd.health">Shopnoltd health</option><option value="remote-device.status">Remote service health</option>
        </select>
        <button type="button" style={{ ...button, background: '#0f766e' }} disabled={diagnosticBusy} onClick={async () => { setDiagnosticBusy(true); setDiagnosticResult(null); try { setDiagnosticResult(await onRunDiagnostic(device, diagnosticOperation)) } catch (error) { setDiagnosticResult({ status: 'error', error: error.message }) } finally { setDiagnosticBusy(false) } }}>{diagnosticBusy ? 'Running…' : 'Run read-only automation'}</button>
      </div>}
      {!device.shared_access && <button type="button" style={{ ...button, background: '#b91c1c' }} onClick={() => onDelete(device)}><Trash2 size={15}/> {admin ? 'Revoke device' : 'Remove device'}</button>}
    </div>
    {diagnosticResult && <pre role="status" style={{ marginTop: 12, padding: 12, borderRadius: 8, background: '#0f172a', color: '#e2e8f0', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', fontSize: 12, maxHeight: 280, overflow: 'auto' }}>{JSON.stringify(diagnosticResult, null, 2)}</pre>}
  </article>
}

export default function Devices({ admin = false }) {
  const platformAdmin = isPlatformAdmin()
  const adminView = admin && platformAdmin
  const [devices, setDevices] = useState([])
  const [platformCatalog, setPlatformCatalog] = useState([])
  const [operatorContract, setOperatorContract] = useState(null)
  const [name, setName] = useState('')
  const [platform, setPlatform] = useState('windows')
  const [clientProfile, setClientProfile] = useState({ os: 'Unknown', osVersion: 'Not reported', browser: 'Unknown', browserVersion: 'Not reported', architecture: 'Browser cannot reliably report this' })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tokenResult, setTokenResult] = useState('')
  const [enrollmentDevice, setEnrollmentDevice] = useState(null)
  const [connectAllBusy, setConnectAllBusy] = useState(false)

  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true)
    setError('')
    try {
      const result = await request('/api/devices')
      setDevices(Array.isArray(result) ? result : [])
      // Keep existing device inventory usable during a staggered frontend/backend rollout.
      try {
        const catalog = await request('/api/platforms')
        setPlatformCatalog(Array.isArray(catalog?.platforms) ? catalog.platforms : [])
        setOperatorContract(catalog?.operator_contract || null)
      } catch {
        setPlatformCatalog([])
        setOperatorContract(null)
      }
    } catch (e) { setError(e.message) } finally { if (!quiet) setLoading(false) }
  }, [])

  useEffect(() => {
    const ua = navigator.userAgent || ''
    const browser = /Edg\//.test(ua) ? 'Microsoft Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Unknown browser'
    const browserVersion = (ua.match(/(?:Edg|OPR|Firefox|Chrome|Version)\/([0-9.]+)/) || [])[1] || 'Unknown'
    const os = /Android/.test(ua) ? 'Android' : /iPhone|iPad|iPod/.test(ua) ? 'iOS/iPadOS' : /Windows NT/.test(ua) ? 'Windows' : /Mac OS X/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : 'Unknown'
    const version = (ua.match(/Android ([0-9.]+)/) || ua.match(/Windows NT ([0-9.]+)/) || ua.match(/Mac OS X ([0-9_]+)/) || [])[1] || 'Not exposed by browser'
    setClientProfile({ os, osVersion: version.replace(/_/g, '.'), browser, browserVersion, architecture: 'Confirm with installed agent' })
    if (os === 'Android') setPlatform('android')
    else if (os === 'iOS/iPadOS') setPlatform('ios')
    else if (os === 'Windows') setPlatform('windows')
    else if (os === 'macOS') setPlatform('macos')
    else if (os === 'Linux') setPlatform('linux')
    load()
    const refresh = window.setInterval(() => { load({ quiet: true }) }, 15000)
    return () => window.clearInterval(refresh)
  }, [load])

  // Inspect only the known PC-1, PC-2, Ubuntu/WSL2, Realme 35 and browser-agent profiles owned by this account.
  // Leave unrelated registrations and cloud services untouched.
  async function connectAllMyDevices() {
    if (adminView || connectAllBusy) return
    setConnectAllBusy(true); setError(''); setNotice('Checking all registered devices…'); setTokenResult(''); setEnrollmentDevice(null)
    try {
      const result = await request('/api/devices')
      const current = Array.isArray(result) ? result : []
      const profileText = d => String(d.name || '') + ' ' + String(d.hostname || '')
      const platformOf = d => String(d.platform || '').toLowerCase()
      const pc1 = current.find(d => platformOf(d) === 'windows' && !/render/i.test(profileText(d)) && /(pc\s*[- ]?\s*1|^shopnoltd(?:\s+shopnoltd)?$)/i.test(profileText(d).trim()))
      const pc2 = current.find(d => platformOf(d) === 'windows' && /pc\s*[- ]?\s*2/i.test(profileText(d)))
      const linux = current.find(d => platformOf(d) === 'linux' && /(ubuntu|wsl)/i.test(profileText(d)))
      const android = current.find(d => platformOf(d) === 'android' && /(realme|android)/i.test(profileText(d)))
      const browserProfiles = current.filter(d => platformOf(d) === 'browser')
      // Known profile labels include ChatGPT Browser Agent; user-named browser profiles are also supported.\n      // A browser profile can be named by the user (for example "Shopnoltd Chrome"),
      // so do not require the words "ChatGPT" or "Browser Agent" to discover it.
      // Prefer an already-connected profile, then a recognizable browser-agent label.
      // If neither is available, select only when exactly one browser profile exists;
      // never silently pair an arbitrary profile when the account has several.
      const browser = browserProfiles.find(d => d.browser_session_status === 'connected')
        || browserProfiles.find(d => /(chatgpt|browser agent|shopnoltd browser|chrome browser|edge browser)/i.test(profileText(d)))
        || (browserProfiles.length === 1 ? browserProfiles[0] : null)
      const render = current.find(d => platformOf(d) === 'render_service' || /render/i.test(profileText(d)))
      const status = []
      if (pc1?.executor_enabled && pc1.status === 'online') status.push('PC-1 Windows: online; existing connection preserved.')
      else if (pc1) status.push('PC-1 Windows: registered; native Windows enrollment still required.')
      else status.push('PC-1 Windows: matching registered profile not found.')
      for (const [label, device] of [['Ubuntu / WSL2', linux], ['PC-2 Windows', pc2], ['Realme 35 Android', android]]) {
        if (!device) status.push(label + ': registered profile not found.')
        else if (device.executor_enabled && device.status === 'online') status.push(label + ': online.')
        else status.push(label + ': waiting for enrollment on that target device.')
      }
      if (browser?.browser_session_status === 'connected') status.push('Browser profile: presence session connected; extension still grants presence only, not tab control.')
      else if (browser) status.push('Browser profile: select Pair Browser Extension on its card to complete the extension handshake.')
      else if (browserProfiles.length > 1) status.push('Browser profiles: multiple profiles found; choose the intended profile manually. Connect All did not guess or pair one.')
      else status.push('Browser profile: no registered profile found.')
      if (render) status.push('Render: cloud service detected; do not install a Windows/Linux host agent into the Render service. It needs its dedicated cloud integration.')
      const nextNative = [linux, pc2, android, pc1].find(d => d && !(d.executor_enabled && d.status === 'online'))
      if (nextNative) {
        const targetPlatform = platformOf(nextNative)
        const paired = await request('/api/devices/' + encodeURIComponent(nextNative.id) + '/pairing', { method: 'POST', body: JSON.stringify({ platform: targetPlatform }) })
        if (!paired?.pairing_secret) throw new Error('The device service did not return a one-time pairing code. No installer was run.')
        setTokenResult(paired.pairing_secret)
        setEnrollmentDevice({ id: nextNative.id, name: nextNative.name, platform: targetPlatform })
        status.push('One-time setup code prepared for ' + (nextNative.name || targetPlatform) + '. Run the displayed setup command on that target device; after it reports online, press Connect All again for the next device.')
      } else {
        status.push('All registered native host profiles are already online. Unsupported profile-only devices still require their dedicated integrations.')
      }
      setNotice(status.join(' '))
      await load({ quiet: true })
    } catch (e) { setError('Connect All stopped safely: ' + e.message) }
    finally { setConnectAllBusy(false) }
  }

  async function addDevice(event) {
    event.preventDefault(); setError(''); setNotice(''); setTokenResult(''); setEnrollmentDevice(null)
    if (!name.trim()) return setError('Enter a name for this device.')
    try {
      await request('/api/devices', { method: 'POST', body: JSON.stringify({ name: name.trim(), platform }) })
      setNotice(platform === 'browser' ? 'Browser profile registered. Use Pair Browser Extension to establish a presence-only session; no host or tab control is granted.' : 'Device registered. Select Auto Connect on its card to create a one-time pairing code for the target device.')
      setName('')
      await load()
    } catch (e) { setError(e.message) }
  }

  async function deleteDevice(device) {
    if (!window.confirm(`Remove ${device.name || 'this device'}? This revokes its Shopnoltd device registration.`)) return
    try { await request('/api/devices/' + encodeURIComponent(device.id), { method: 'DELETE' }); setNotice('Device registration revoked.'); await load() }
    catch (e) { setError(e.message) }
  }

  async function createPairing(device) {
    const platform = String(device.platform || '').toLowerCase()
    // The authenticated gateway binds pairing to the registered target platform.
    // Browser OS is advisory and must not block pairing from a different host (e.g. Windows Chrome -> WSL/Linux).
    if (!['windows', 'linux', 'macos', 'android', 'termux'].includes(platform)) {
      setError(platform === 'ios' ? 'iOS does not permit this background native-agent workflow.' : 'Browser and this device type do not support a native Shopnoltd executor.')
      return
    }
    if (!/^[A-Za-z0-9_-]{10,100}$/.test(String(device.id || ''))) { setError('Device ID format is invalid; refresh the device list.'); return }
    try {
      const result = await request('/api/devices/' + encodeURIComponent(device.id) + '/pairing', {
        method: 'POST',
        body: JSON.stringify({ platform: String(device.platform || '').toLowerCase() }),
      })
      setTokenResult(result.pairing_secret || '')
      setEnrollmentDevice({ id: device.id, name: device.name, platform: device.platform })
      setNotice('A one-time pairing code was created. It expires in 10 minutes and is consumed by the target device installer.')
    } catch (e) { setError(e.message) }
  }

  async function createBrowserPairing(device) {
    const choice = window.prompt('Browser session duration:\n1 = 12 hours (fixed expiry)\n2 = Renewable while active (12-hour idle expiry; revocable)', '2')
    if (choice === null) return
    if (!['1', '2'].includes(choice.trim())) return setError('Choose 1 or 2 for the browser session duration.')
    const sessionMode = choice.trim() === '2' ? 'renewable' : 'fixed'
    try {
      const result = await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-session/pairing', { method: 'POST', body: JSON.stringify({ session_mode: sessionMode }) })
      if (result?.ok !== true || result.device_id !== device.id || typeof result.pairing_secret !== 'string' || result.pairing_secret.length < 32) throw new Error('The server did not return a valid one-time browser pairing grant.')
      // Never pass a pairing secret through window.postMessage: any same-origin
      // page script can observe it. The user enters it only in the extension popup.
      setTokenResult(result.pairing_secret)
      setEnrollmentDevice({ id: device.id, name: device.name, platform: 'browser', sessionMode })
      setNotice('Pairing code created. Please enter it manually in the Shopnoltd Browser Extension popup. The server has not confirmed a connected browser session until its first authenticated heartbeat.')
    } catch (e) { setError(e.message) }
  }
  async function revokeBrowserSession(device) {
    if (!window.confirm('Disconnect and revoke this browser session?')) return
    try { await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-session', { method: 'DELETE' }); setNotice('Browser session revoked.'); await load() }
    catch (e) { setError(e.message) }
  }

  async function shareDevice(device) {
    const raw = window.prompt('Invitation expiry in hours (1–168):', '24')
    if (raw === null) return
    const hours = Number(raw)
    if (!Number.isInteger(hours) || hours < 1 || hours > 168) return setError('Enter a whole number between 1 and 168.')
    try {
      const result = await request('/api/devices/' + encodeURIComponent(device.id) + '/shares', { method: 'POST', body: JSON.stringify({ expires_in_hours: hours }) })
      setTokenResult(result.share_url || '')
      setEnrollmentDevice(null)
      setNotice('Single-use invitation created. Share it only with the intended Shopnoltd user.')
    } catch (e) { setError(e.message) }
  }

  async function connectDevice(device) {
    if (!window.confirm('Open the separately installed MeshCentral remote session for ' + (device.name || 'this device') + '? Screen viewing/control is available only if its remote agent and permissions are active.')) return
    const popup = window.open('about:blank', '_blank')
    if (popup) popup.opener = null
    try {
      const result = await request('/api/connect/' + encodeURIComponent(device.id))
      if (!result.connect_url) throw new Error('Gateway did not return a connection URL.')
      if (popup) popup.location = result.connect_url
      else window.location.assign(result.connect_url)
    } catch (e) {
      if (popup) popup.close()
      setError(e.message)
    }
  }

  async function runApprovedDiagnostic(device, operation) {
    const allowed = ['system.info', 'memory.status', 'disk.status', 'shopnoltd.health', 'remote-device.status']
    if (!allowed.includes(operation)) throw new Error('This operation is not in the read-only automation allowlist.')
    const created = await request('/api/devices/' + encodeURIComponent(device.id) + '/automation/jobs', {
      method: 'POST', body: JSON.stringify({ operation })
    })
    if (!created?.job_id || created.device_id !== device.id) throw new Error('The gateway did not return a valid automation job.')
    let latest = created
    for (let attempt = 0; attempt < 25; attempt += 1) {
      if (['completed', 'failed', 'cancelled'].includes(latest.status)) return latest
      await new Promise(resolve => window.setTimeout(resolve, 1200))
      latest = await request('/api/devices/' + encodeURIComponent(device.id) + '/automation/jobs/' + encodeURIComponent(created.job_id))
      if (latest?.device_id !== device.id || latest?.id !== created.job_id) throw new Error('Automation job identity could not be verified.')
    }
    return { ...latest, notice: 'Still running; refresh and retry the status check later. No additional job was submitted.' }
  }

  async function copy(value) {
    try { await navigator.clipboard.writeText(value); setNotice('Copied to clipboard.') }
    catch { window.prompt('Copy this value:', value) }
  }

  return <main style={shell}>
    <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', marginBottom: 18 }}>
      <div style={{ marginRight: 'auto' }}>
        <h1 style={{ margin: 0 }}>{adminView ? 'Authorized Devices' : 'My Devices'}</h1>
        <p style={{ margin: '6px 0 0', color: '#64748b' }}>{adminView ? 'Platform-wide device registry. Device actions are audited by the gateway.' : 'Connect and manage devices registered to your Shopnoltd account.'}</p>
      </div>
      <button type="button" style={button} onClick={load} disabled={loading}><RefreshCw size={15}/> Refresh</button>
      {!adminView && <button type="button" style={{ ...button, background: "#0369a1" }} onClick={connectAllMyDevices} disabled={connectAllBusy || loading}><ShieldCheck size={15}/>{connectAllBusy ? "Checking connections…" : "Connect All My Devices"}</button>}
      <Link to="/account">Account settings</Link>
    </div>

    <section style={{ ...card, background: '#f8fafc' }} aria-label="Detected client compatibility"><b>Detected this browser</b><div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 8, marginTop: 8, fontSize: 13 }}><span>OS: {clientProfile.os}</span><span>Browser: {clientProfile.browser} {clientProfile.browserVersion}</span><span>OS version: {clientProfile.osVersion}</span><span>Architecture: {clientProfile.architecture}</span></div><p style={{ margin: '8px 0 0', color: '#64748b', fontSize: 12 }}>Browser detection is advisory only. The installed agent reports the authoritative OS version and CPU architecture. TV, iOS, browser and Render profiles do not get native host installers until their dedicated integrations exist.</p></section>
    <section style={card} aria-label="Universal platform capabilities">
      <h2 style={{ margin: '0 0 6px', fontSize: 18 }}>Universal Platform Compatibility</h2>
      <p style={{ margin: '0 0 12px', color: '#64748b', fontSize: 13 }}>One Shopnoltd account across device families. Availability below comes from the authenticated platform manifest; a registered or online device does not imply remote-control capability.</p>
      {platformCatalog.length ? <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(210px,1fr))', gap: 9 }}>
        {platformCatalog.map(item => <div key={item.id} style={{ border: '1px solid #e2e8f0', borderRadius: 10, padding: 11 }}>
          <b>{item.label || item.id}</b>
          <div style={{ color: '#64748b', fontSize: 12, marginTop: 4 }}>{item.family || 'platform'} · {item.installer?.status || 'capability status not reported'}</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 8 }}>
            {Object.entries(item.capabilities || {}).map(([key, value]) => <span key={key} title={key + ': ' + value} style={{ background: value === 'supported_verified' ? '#dcfce7' : value === 'experimental' ? '#fef3c7' : '#f1f5f9', borderRadius: 6, padding: '3px 6px', fontSize: 11 }}>{key.replace(/_/g, ' ')}: {value}</span>)}
          </div>
          {item.browser_engines?.length > 0 && <div style={{ color: '#475569', fontSize: 12, marginTop: 8 }}>Browsers: {item.browser_engines.flatMap(engine => engine.browsers || []).join(', ')}</div>}
        </div>)}
      </div> : <p style={{ color: '#64748b', fontSize: 13 }}>Platform capability manifest unavailable. Device inventory remains available; compatibility is not assumed.</p>}
      {operatorContract && <p style={{ color: '#64748b', fontSize: 11, margin: '12px 0 0' }}>Operator contract v{operatorContract.version || '—'} · least privilege · explicit consent · per-device revocation · audited actions</p>}
    </section>
    {error && <div role="alert" style={{ ...card, borderColor: '#fecaca', color: '#991b1b' }}>{error}</div>}
    {notice && <div role="status" style={{ ...card, borderColor: '#bbf7d0', color: '#166534' }}>{notice}</div>}
    {tokenResult && <div style={{ ...card, borderColor: '#93c5fd' }}>
      <b>{tokenResult.startsWith('http') ? 'Single-use device invitation' : enrollmentDevice?.platform === 'browser' ? 'One-time Browser Extension pairing code' : 'One-time device pairing code'}</b>
      <p style={{ color: '#64748b', fontSize: 13 }}>{tokenResult.startsWith('http') ? 'This single-use invitation expires at the time shown by the invitation service. Share it only with the intended Shopnoltd user.' : 'This pairing code expires in 10 minutes, is valid for this device and platform only, and can be used once. Keep it private; the local installer exchanges it directly over HTTPS.'}</p>
      <code style={{ display: 'block', overflowWrap: 'anywhere', padding: 10, background: '#f1f5f9', borderRadius: 8 }}>{tokenResult}</code>
      <button type="button" style={{ ...button, marginTop: 10 }} onClick={() => copy(tokenResult)}><Copy size={15}/> Copy</button>
      <button type="button" style={{ ...button, marginTop: 10, marginLeft: 8, background: '#475569' }} onClick={() => { setTokenResult(''); setEnrollmentDevice(null) }}>Hide</button>
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'browser' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Browser Extension · Presence-only MVP</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>Install the updated Browser Session Connector in this browser profile, then enter the device ID and one-time code in its popup. The website does not pass pairing secrets to page scripts. The extension only sends a session heartbeat; it cannot read or control tabs, pages, files, or the host computer.</p>
        <p style={{ color: '#64748b', fontSize: 12 }}>{enrollmentDevice?.sessionMode === 'renewable' ? 'Unlimited mode: the extension renews the 12-hour rolling lease while it is running and sending heartbeats. If the browser stays offline for 12 hours, the session expires. You can revoke it here at any time.' : 'Fixed mode: the session expires after 12 hours. You can revoke it here at any time.'} This is a connection/presence test, not remote browser control.</p>
      </div>}
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'windows' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Auto Connect · Windows</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>On the target Windows PC, open PowerShell as Administrator and run the copied command. The installer downloads the approved outbound-only agent, asks for this one-time pairing code through a hidden prompt, locks down its credential file and starts at user logon. Python 3 must already be installed.</p>
        <button type="button" style={button} onClick={() => copy(windowsAutoConnectCommand(enrollmentDevice.id))}><Copy size={15}/> Copy Windows setup command</button>
        <p style={{ color: '#64748b', fontSize: 12 }}>This agent reports device health, network/IP and approved diagnostics. It does not stream the screen; remote desktop requires the separately authorized MeshCentral agent.</p>
      </div>}
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'linux' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Auto Connect · Linux / WSL (systemd)</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>On the target Linux/WSL terminal, use the setup command below. This installer requires Python 3 and an active systemd service manager; WSL must have systemd enabled. It asks for the one-time pairing code through hidden input and installs the outbound executor service.</p>
        <button type="button" style={button} onClick={() => copy(linuxAutoConnectCommand(enrollmentDevice.id))}><Copy size={15}/> Copy Linux / WSL setup command</button>
        <p style={{ color: '#64748b', fontSize: 12 }}>This is for systemd-based Linux/WSL only; it does not install a remote-screen agent. Do not run it on macOS or non-systemd Linux distributions.</p>
      </div>}
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'macos' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Auto Connect · macOS</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>On the target Mac, open Terminal and run the setup command. It downloads the SHA-256-pinned agent, requests the one-time pairing code with hidden input, and installs a per-user LaunchAgent. No sudo or inbound listener is used.</p>
        <button type="button" style={button} onClick={() => copy(macosAutoConnectCommand(enrollmentDevice.id))}><Copy size={15}/> Copy macOS setup command</button>
        <p style={{ color: '#64748b', fontSize: 12 }}>The agent reports heartbeat, network profile and approved diagnostics. It does not provide screen control. Physical Mac verification is still required before calling this production-verified.</p>
      </div>}
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'android' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Auto Connect · Android / Termux</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>Install and open <a href="https://f-droid.org/packages/com.termux/" target="_blank" rel="noopener noreferrer">Termux from F-Droid</a> on the Realme phone, then run the copied command there. The lightweight agent installs Python, asks for this pairing code through a hidden prompt and starts outbound heartbeat/network diagnostics.</p>
        <button type="button" style={button} onClick={() => copy(androidAutoConnectCommand(enrollmentDevice.id))}><Copy size={15}/> Copy Android / Termux setup command</button>
        <p style={{ color: '#64748b', fontSize: 12 }}>For restart after reboot, install Termux:Boot and allow Termux background activity in Android battery settings. This experimental agent does not capture or control the phone screen.</p>
      </div>}
    </div>}

    {!adminView && <form onSubmit={addDevice} style={{ ...card, display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 10, alignItems: 'end' }}>
      <label style={{ display: 'grid', gap: 5, fontSize: 13 }}>Device name<input style={input} value={name} onChange={e => setName(e.target.value)} placeholder="e.g. My Windows PC" maxLength={80}/></label>
      <label style={{ display: 'grid', gap: 5, fontSize: 13 }}>Platform<select style={input} value={platform} onChange={e => setPlatform(e.target.value)}><option value="windows">Windows</option><option value="linux">Linux / WSL (systemd)</option><option value="macos">macOS</option><option value="android">Android phone / tablet</option><option value="android_tv">Android TV / Google TV (profile only)</option><option value="tizen_tv">Samsung Tizen TV (profile only)</option><option value="webos_tv">LG webOS TV (profile only)</option><option value="roku_tv">Roku TV (profile only)</option><option value="ios">iPhone / iPad (profile only)</option><option value="browser">Browser profile (extension presence connector)</option><option value="render_service">Render cloud service</option><option value="other">Other</option></select></label>
      <button type="submit" style={button}><Plus size={16}/> {platform === 'browser' ? 'Register Profile' : 'Connect Device'}</button>
    </form>}

    <div style={{ display: 'flex', gap: 8, alignItems: 'center', margin: '18px 0 12px', color: '#475569' }}><ShieldCheck size={17}/><b>{devices.length} {adminView ? 'registered devices across Shopnoltd' : 'devices available to your account'}</b></div>
    {loading ? <div style={card}>Loading devices…</div> : devices.length ? devices.map(device => <DeviceCard key={device.id} device={device} admin={adminView} onDelete={deleteDevice} onShare={shareDevice} onAutoConnect={createPairing} onBrowserPair={createBrowserPairing} onBrowserRevoke={revokeBrowserSession} onConnect={connectDevice} onRunDiagnostic={runApprovedDiagnostic}/>) : <div style={card}><h2 style={{ marginTop: 0 }}>No devices registered</h2><p style={{ color: '#64748b' }}>Add a device above to create its account-owned enrollment record. An agent must be installed separately before the device can report online.</p></div>}
    <p style={{ color: '#64748b', fontSize: 12, lineHeight: 1.6 }}>Security: ownership is assigned by the authenticated gateway, not by browser-supplied user IDs. Remote control is available only after a device agent is enrolled and linked. Android Termux enrollment is experimental and limited to heartbeat, network inventory and approved diagnostics; it does not provide screen control. iOS native-agent support is not yet available. Desktop remote screen access requires a separately authorized MeshCentral agent.</p>
  </main>
}
