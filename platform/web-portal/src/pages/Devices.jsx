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
  return "$u='" + AGENT_RAW + "/install-windows.ps1';$p=Join-Path $env:TEMP 'shopnoltd-device-install.ps1';Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile $p;powershell.exe -NoProfile -ExecutionPolicy Bypass -File $p -DeviceId '" + deviceId + "' -GatewayUrl 'https://devices.shopnoltd.dpdns.org'"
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

function DeviceCard({ device, admin, onDelete, onShare, onAutoConnect, onBrowserPair, onBrowserRevoke, onConnect }) {
  const [busy, setBusy] = useState(false)
  const [browserSessionMode, setBrowserSessionMode] = useState('renewable')
  const [remoteSetupOpen, setRemoteSetupOpen] = useState(false)
  const platform = String(device.platform || '').toLowerCase()
  const mobile = ['android', 'ios', 'termux'].includes(platform)
  const supported = ['windows', 'linux', 'macos', 'android', 'termux'].includes(platform)
  const browserProfileOnly = platform === 'browser'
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
      <div><dt style={{ color: '#64748b' }}>Remote Desktop</dt><dd style={{ margin: '3px 0' }}>{device.remote_capabilities?.screen_view === 'configured_via_meshcentral' ? 'Agent linked · live session checked on connect' : device.remote_capabilities?.screen_view === 'browser_tab_only' ? 'Authorized browser tab only' : device.remote_capabilities?.screen_view === 'not_available' ? 'Not available' : browserProfileOnly ? 'Not available for browser profiles' : mobile ? 'Native mobile control integration required' : device.meshcentral_node_id ? 'Linked · capability check pending' : 'Setup required'}</dd></div>
      <div><dt style={{ color: '#64748b' }}>Input Control</dt><dd style={{ margin: '3px 0' }}>{device.remote_capabilities?.remote_input === 'configured_via_meshcentral' ? 'Configured · live session checked on connect' : device.remote_capabilities?.remote_input === 'browser_session_only' ? 'Authorized browser session only' : 'Not implemented for this device'}</dd></div>
    </dl>
    {device.remote_capabilities?.requirements?.length > 0 && <p style={{ margin: '-4px 0 14px', color: '#64748b', fontSize: 12, lineHeight: 1.5 }}>{device.remote_capabilities.requirements.join(' ')}</p>}
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      {!admin && !device.shared_access && browserProfileOnly && <><label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#334155' }}>Session <select aria-label="Browser session duration" value={browserSessionMode} onChange={event => setBrowserSessionMode(event.target.value)} disabled={busy} style={{ ...input, padding: '8px 9px' }}><option value="renewable">Auto-renew while active</option><option value="fixed">12 hours</option></select></label><button type="button" style={button} disabled={busy} onClick={async () => { setBusy(true); try { await onBrowserPair(device, browserSessionMode) } finally { setBusy(false) } }}>{busy ? 'Creating code…' : 'Pair Browser Extension'}</button></>}
      {!admin && !device.shared_access && browserProfileOnly && device.browser_session_status !== 'not_paired' && <button type="button" style={{ ...button, background: '#b91c1c' }} disabled={busy} onClick={async () => { setBusy(true); try { await onBrowserRevoke(device) } finally { setBusy(false) } }}>Revoke Browser Session</button>}
      {!admin && !device.shared_access && supported && (!device.executor_enabled || device.status !== 'online') && <button type="button" style={button} disabled={busy} onClick={async () => { setBusy(true); try { await onAutoConnect(device) } finally { setBusy(false) } }}>{platform === 'android' || platform === 'termux' ? (device.executor_enabled ? 'Reconnect diagnostics agent' : 'Enroll diagnostics agent') : (device.executor_enabled ? 'Reconnect Agent' : 'Auto Connect')}</button>}
      {!admin && !device.shared_access && !device.executor_enabled && !supported && <span style={{ color: '#64748b', fontSize: 12, alignSelf: 'center' }}>{platform === 'ios' ? 'iOS background agent is not supported' : platform === 'browser' ? 'Browser profiles use a separate extension presence session; no host or tab control is granted.' : 'No native agent is available for this platform'}</span>}
      {!admin && !device.shared_access && <button type="button" style={{ ...button, background: '#334155' }} onClick={() => onShare(device)}>Share device</button>}
      {!mobile && !browserProfileOnly && !device.meshcentral_node_id && <button type="button" style={{ ...button, background: '#0369a1' }} onClick={() => setRemoteSetupOpen(value => !value)}><Monitor size={15}/> {remoteSetupOpen ? 'Hide Remote Desktop setup' : 'Set up Remote Desktop'}</button>}
      {device.meshcentral_node_id && !mobile && !browserProfileOnly && <button type="button" style={{ ...button, background: '#0369a1' }} onClick={() => onConnect(device)}><ExternalLink size={15}/> Remote Desktop</button>}
      {!device.shared_access && <button type="button" style={{ ...button, background: '#b91c1c' }} onClick={() => onDelete(device)}><Trash2 size={15}/> {admin ? 'Revoke device' : 'Remove device'}</button>}
    </div>
    {remoteSetupOpen && !mobile && !browserProfileOnly && <section style={{ marginTop: 14, padding: 14, borderRadius: 10, border: '1px solid #bfdbfe', background: '#eff6ff' }} aria-label="Remote Desktop setup instructions">
      <h3 style={{ margin: '0 0 8px', fontSize: 15 }}>Set up Remote Desktop for this PC</h3>
      <ol style={{ margin: '0 0 12px', paddingLeft: 20, color: '#334155', fontSize: 13, lineHeight: 1.65 }}>
        <li>Open the Shopnoltd Remote Desktop portal and sign in with the account authorized for this device.</li>
        <li>Download the official MeshCentral agent for the correct device group and install it on this PC.</li>
        <li>Wait until this PC appears online in the Remote Desktop portal.</li>
        <li>Return to My Devices. The MeshCentral node must be verified and linked to this Shopnoltd device before Remote Desktop can be enabled.</li>
      </ol>
      <a href="https://remote.shopnoltd.dpdns.org/" target="_blank" rel="noopener noreferrer" style={{ ...button, background: '#1d4ed8', textDecoration: 'none' }}><ExternalLink size={15}/> Open Remote Desktop portal</a>
      <p style={{ margin: '10px 0 0', color: '#475569', fontSize: 12, lineHeight: 1.5 }}>Security check: installing the agent alone does not grant access. Shopnoltd must verify that the MeshCentral node belongs to this device before linking it. Do not paste another device’s node ID.</p>
    </section>}
  </article>
}

export default function Devices({ admin = false }) {
  const platformAdmin = isPlatformAdmin()
  const adminView = admin && platformAdmin
  const [devices, setDevices] = useState([])
  const [name, setName] = useState('')
  const [platform, setPlatform] = useState('windows')
  const [clientProfile, setClientProfile] = useState({ os: 'Unknown', osVersion: 'Not reported', browser: 'Unknown', browserVersion: 'Not reported', architecture: 'Browser cannot reliably report this' })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tokenResult, setTokenResult] = useState('')
  const [windowsBootstrap, setWindowsBootstrap] = useState(null)
  const [showTokenResult, setShowTokenResult] = useState(false)
  const [enrollmentDevice, setEnrollmentDevice] = useState(null)
  const [connectAllBusy, setConnectAllBusy] = useState(false)
  const [showConnectWizard, setShowConnectWizard] = useState(false)
  const [connectName, setConnectName] = useState('')
  const [connectPlatform, setConnectPlatform] = useState('windows')
  const [connectBusy, setConnectBusy] = useState(false)

  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true)
    setError('')
    try {
      const result = await request('/api/devices')
      const rows = Array.isArray(result) ? result : []
      // One owner-scoped capability request avoids an N+1 API burst on large device inventories.
      let capabilityById = new Map()
      try {
        const response = await request('/api/devices/capabilities')
        capabilityById = new Map((Array.isArray(response?.devices) ? response.devices : []).map(item => [item.device_id, item.capabilities]))
      } catch {
        // Keep inventory visible if the capability endpoint is temporarily unavailable.
      }
      setDevices(rows.map(device => ({ ...device, remote_capabilities: capabilityById.get(device.id) || null })))
    } catch (e) { setError(e.message) } finally { if (!quiet) setLoading(false) }
  }, [])

  useEffect(() => {
    const ua = navigator.userAgent || ''
    const browser = /Edg\//.test(ua) ? 'Microsoft Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'Unknown browser'
    const browserVersion = (ua.match(/(?:Edg|OPR|Firefox|Chrome|Version)\/([0-9.]+)/) || [])[1] || 'Unknown'
    const os = /Android/.test(ua) ? 'Android' : /iPhone|iPad|iPod/.test(ua) ? 'iOS/iPadOS' : /Windows NT/.test(ua) ? 'Windows' : /Mac OS X/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : 'Unknown'
    const version = (ua.match(/Android ([0-9.]+)/) || ua.match(/Windows NT ([0-9.]+)/) || ua.match(/Mac OS X ([0-9_]+)/) || [])[1] || 'Not exposed by browser'
    setClientProfile({ os, osVersion: version.replace(/_/g, '.'), browser, browserVersion, architecture: 'Confirm with installed agent' })
    const friendlyOs = os === 'Windows' ? 'Windows PC' : os === 'macOS' ? 'Mac' : os === 'Linux' ? 'Linux PC' : os === 'Android' ? 'Android device' : os === 'iOS/iPadOS' ? 'iPhone or iPad' : 'Device'
    const suggestedName = `${friendlyOs} (${browser})`
    setConnectName(current => current.trim() ? current : suggestedName)
    if (os === 'Android') { setPlatform('android'); setConnectPlatform('android') }
    else if (os === 'iOS/iPadOS') { setPlatform('ios'); setConnectPlatform('ios') }
    else if (os === 'Windows') { setPlatform('windows'); setConnectPlatform('windows') }
    else if (os === 'macOS') { setPlatform('macos'); setConnectPlatform('macos') }
    else if (os === 'Linux') { setPlatform('linux'); setConnectPlatform('linux') }
    load()
    const refresh = window.setInterval(() => { load({ quiet: true }) }, 15000)
    return () => window.clearInterval(refresh)
  }, [load])

  // Inspect only the known PC-1, PC-2, Ubuntu/WSL2, Realme 35 and browser-agent profiles owned by this account.
  // Leave unrelated registrations and cloud services untouched.
  async function connectAllMyDevices() {
    if (adminView || connectAllBusy) return
    setConnectAllBusy(true); setError(''); setNotice('Checking all registered devices…'); setTokenResult(''); setWindowsBootstrap(null); setEnrollmentDevice(null)
    try {
      const result = await request('/api/devices')
      const current = Array.isArray(result) ? result : []
      if (current.length === 0) {
        setNotice('No devices are registered to this Shopnoltd account yet. Add your first device, then use Auto Connect on its device card. No device or pairing record was created.')
        await load({ quiet: true })
        return
      }
      const profileText = d => String(d.name || '') + ' ' + String(d.hostname || '')
      const platformOf = d => String(d.platform || '').toLowerCase()
      const pc1 = current.find(d => platformOf(d) === 'windows' && !/render/i.test(profileText(d)) && /(pc\s*[- ]?\s*1|^shopnoltd(?:\s+shopnoltd)?$)/i.test(profileText(d).trim()))
      const pc2 = current.find(d => platformOf(d) === 'windows' && /pc\s*[- ]?\s*2/i.test(profileText(d)))
      const linux = current.find(d => platformOf(d) === 'linux' && /(ubuntu|wsl)/i.test(profileText(d)))
      const android = current.find(d => platformOf(d) === 'android' && /(realme|android)/i.test(profileText(d)))
      const browser = current.find(d => platformOf(d) === 'browser' && /(chatgpt|browser agent)/i.test(profileText(d)))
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
      if (browser?.browser_session_status === 'connected') status.push('ChatGPT Browser Agent: presence session connected; extension still grants presence only, not tab control.')
      else if (browser) status.push('ChatGPT Browser Agent: select Pair Browser Extension on its card to complete the extension handshake.')
      else status.push('ChatGPT Browser Agent: browser profile not found.')
      if (render) status.push('Render: cloud service detected; do not install a Windows/Linux host agent into the Render service. It needs its dedicated cloud integration.')
      const nextNative = [pc1, linux, pc2, android].find(d => d && !(d.executor_enabled && d.status === 'online'))
      if (nextNative) {
        const targetPlatform = platformOf(nextNative)
        const paired = await request('/api/devices/' + encodeURIComponent(nextNative.id) + '/pairing', { method: 'POST', body: JSON.stringify({ platform: targetPlatform }) })
        if (!paired?.pairing_secret) throw new Error('The device service did not return a one-time pairing code. No installer was run.')
        setShowTokenResult(false)
        if (targetPlatform === 'windows') setWindowsBootstrap({ id: nextNative.id, name: nextNative.name, secret: paired.pairing_secret })
        else setTokenResult(paired.pairing_secret)
        setEnrollmentDevice({ id: nextNative.id, name: nextNative.name, platform: targetPlatform })
        status.push((targetPlatform === 'windows' ? 'One-click Windows setup file ready for ' : 'One-time setup code prepared for ') + (nextNative.name || targetPlatform) + '. Complete setup on that target device, then press Connect All again for the next device.')
      } else {
        status.push('All registered native host profiles are already online. Unsupported profile-only devices still require their dedicated integrations.')
      }
      setNotice(status.join(' '))
      await load({ quiet: true })
    } catch (e) { setError('Connect All stopped safely: ' + e.message) }
    finally { setConnectAllBusy(false) }
  }

  async function addDevice(event) {
    event.preventDefault(); setError(''); setNotice(''); setTokenResult(''); setWindowsBootstrap(null); setEnrollmentDevice(null)
    if (!name.trim()) return setError('Enter a name for this device.')
    try {
      await request('/api/devices', { method: 'POST', body: JSON.stringify({ name: name.trim(), platform }) })
      setNotice(platform === 'browser' ? 'Browser profile registered. Use Pair Browser Extension to establish a presence-only session; no host or tab control is granted.' : 'Device registered. Select Auto Connect on its card to create a one-time pairing code for the target device.')
      setName('')
      await load()
    } catch (e) { setError(e.message) }
  }

  async function startUniversalConnect(event) {
    event.preventDefault()
    if (connectBusy) return
    const selectedPlatform = String(connectPlatform || '').toLowerCase()
    const selectedName = connectName.trim()
    if (!selectedName) { setError('Enter a name for this device.'); return }
    setConnectBusy(true)
    setError('')
    setNotice('Registering this device securely…')
    setTokenResult('')
    setWindowsBootstrap(null)
    setEnrollmentDevice(null)
    let created = null
    try {
      created = await request('/api/devices', {
        method: 'POST',
        body: JSON.stringify({ name: selectedName, platform: selectedPlatform }),
      })
      const deviceId = created?.id || created?.device_id
      if (!deviceId) {
        setShowConnectWizard(false)
        setError('The device was registered, but the gateway did not return its device ID. Refresh the list before trying again; do not register it a second time.')
        await load()
        return
      }

      if (['windows', 'linux', 'macos', 'android', 'termux'].includes(selectedPlatform)) {
        const paired = await request('/api/devices/' + encodeURIComponent(deviceId) + '/pairing', {
          method: 'POST',
          body: JSON.stringify({ platform: selectedPlatform }),
        })
        if (!paired?.pairing_secret) throw new Error('The device is registered, but the pairing service did not return a one-time code.')
        if (selectedPlatform === 'windows') setWindowsBootstrap({ id: deviceId, name: selectedName, secret: paired.pairing_secret })
        else setTokenResult(paired.pairing_secret)
        setEnrollmentDevice({ id: deviceId, name: selectedName, platform: selectedPlatform })
        setNotice('Device registered. Run the setup instructions on the target device to complete its secure connection.')
      } else if (selectedPlatform === 'browser') {
        const paired = await request('/api/devices/' + encodeURIComponent(deviceId) + '/browser-session/pairing', {
          method: 'POST',
          body: JSON.stringify({ session_mode: 'renewable' }),
        })
        if (!paired?.pairing_secret) throw new Error('The browser profile is registered, but the extension pairing service did not return a one-time code.')
        setTokenResult(paired.pairing_secret)
        setEnrollmentDevice({ id: deviceId, name: selectedName, platform: 'browser', sessionMode: 'renewable' })
        setNotice('Browser profile registered. Pair the Shopnoltd Browser Extension to establish presence; this does not grant tab control.')
      } else {
        setNotice(selectedPlatform === 'ios'
          ? 'Device profile registered. iOS/iPadOS native background agent is not currently supported.'
          : 'Device profile registered. A native Shopnoltd agent is not currently available for this platform.')
      }
      setShowConnectWizard(false)
      setConnectName('')
      await load()
    } catch (e) {
      if (created?.id || created?.device_id) {
        setShowConnectWizard(false)
        setError('Device registration succeeded, but pairing did not complete: ' + e.message + ' Use Reconnect Agent on the registered device card; do not add the device again.')
        await load()
      } else {
        setError(e.message)
      }
    } finally {
      setConnectBusy(false)
    }
  }

  async function deleteDevice(device) {
    if (!window.confirm(`Remove ${device.name || 'this device'}? This revokes its Shopnoltd device registration.`)) return
    try { await request('/api/devices/' + encodeURIComponent(device.id), { method: 'DELETE' }); setNotice('Device registration revoked.'); await load() }
    catch (e) { setError(e.message) }
  }

  async function createPairing(device) {
    setError(''); setNotice(''); setTokenResult(''); setWindowsBootstrap(null); setEnrollmentDevice(null)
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
      setShowTokenResult(false)
      if (platform === 'windows') setWindowsBootstrap({ id: device.id, name: device.name, secret: result.pairing_secret || '' })
      else setTokenResult(result.pairing_secret || '')
      setEnrollmentDevice({ id: device.id, name: device.name, platform: device.platform })
      setNotice(platform === 'windows' ? 'A one-time Windows setup grant was created. Download the setup file and open it on the target PC.' : 'A one-time pairing code was created. It expires in 10 minutes and is consumed by the target device installer.')
    } catch (e) { setError(e.message) }
  }

  function downloadWindowsBootstrap() {
    if (!windowsBootstrap?.secret || !windowsBootstrap?.id) { setError('The one-time setup grant is unavailable. Create a fresh Auto Connect pairing.'); return }
    const q = value => String(value).replace(/'/g, "''")
    const lines = [
      "$ErrorActionPreference = 'Stop'",
      "$identity = [Security.Principal.WindowsIdentity]::GetCurrent()",
      "$principal = [Security.Principal.WindowsPrincipal]::new($identity)",
      "if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File \"' + $PSCommandPath + '\"'); exit }",
      "$pairingSecret = '" + q(windowsBootstrap.secret) + "'",
      "$deviceId = '" + q(windowsBootstrap.id) + "'",
      "$installerUrl = 'https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/16a26d7c50cf1841540a985bddbcaeb733d0a4ce/platform/remote-device/executor/install-windows.ps1'",
      "$expectedInstallerSha256 = 'd5099784a11ad9972d5b2098400c76e3457f824e88170829a03c29a5269e6c0b'",
      "$installerPath = Join-Path $env:TEMP ('shopnoltd-installer-' + [guid]::NewGuid().ToString('N') + '.ps1')",
      "try {",
      "  Invoke-WebRequest -UseBasicParsing -Uri $installerUrl -TimeoutSec 90 -OutFile $installerPath",
      "  $actualInstallerSha256 = (Get-FileHash -LiteralPath $installerPath -Algorithm SHA256).Hash.ToLowerInvariant()",
      "  if ($actualInstallerSha256 -ne $expectedInstallerSha256) { throw 'Downloaded Shopnoltd installer failed its SHA-256 integrity check.' }",
      "  & $installerPath -DeviceId $deviceId -GatewayUrl 'https://devices.shopnoltd.dpdns.org' -PairingSecret $pairingSecret",
      "  Write-Host 'Shopnoltd setup finished. Refresh My Devices in 30-90 seconds to verify heartbeat.' -ForegroundColor Green",
      "} finally { $pairingSecret = $null; Remove-Item -LiteralPath $installerPath -Force -ErrorAction SilentlyContinue; if ($PSCommandPath) { Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue } }"
    ]
    const url = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' }))
    const a = document.createElement('a'); a.href = url; a.download = 'Shopnoltd-Connect-' + windowsBootstrap.id + '.ps1'; document.body.appendChild(a); a.click(); a.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1500)
    setWindowsBootstrap(null)
    setNotice('Setup file downloaded. Open it on the target Windows PC and approve the UAC prompt. The one-time pairing grant is kept in the local file and the file deletes itself after execution.')
  }
  async function createBrowserPairing(device, selectedMode = 'renewable') {
    // Native prompt dialogs may be suppressed by embedded browsers; use the inline selector instead.
    const sessionMode = selectedMode === 'fixed' ? 'fixed' : 'renewable'
    setError('')
    setNotice('Creating a one-time browser pairing code…')
    setTokenResult('')
    setWindowsBootstrap(null)
    setEnrollmentDevice(null)
    try {
      const result = await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-session/pairing', { method: 'POST', body: JSON.stringify({ session_mode: sessionMode }) })
      if (!result?.pairing_secret) throw new Error('The browser pairing service did not return a pairing code. Refresh and try again.')
      setShowTokenResult(false)
      setTokenResult(result.pairing_secret)
      setEnrollmentDevice({ id: device.id, name: device.name, platform: 'browser', sessionMode })
      setNotice(sessionMode === 'renewable' ? 'Renewable browser pairing code created. It expires in 10 minutes and can be used once.' : '12-hour browser pairing code created. It expires in 10 minutes and can be used once.')
    } catch (e) { setNotice(''); setError(e.message || 'Could not create the browser pairing code.') }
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
      setShowTokenResult(false)
      setTokenResult(result.share_url || '')
      setEnrollmentDevice(null)
      setNotice('Single-use invitation created. Share it only with the intended Shopnoltd user.')
    } catch (e) { setError(e.message) }
  }

  async function connectDevice(device) {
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
      <button type="button" style={{ ...button, background: "#0369a1" }} onClick={() => { setError(''); setNotice(''); setConnectName(''); setShowConnectWizard(true) }} disabled={connectBusy || loading}><Plus size={15}/> Connect Device</button>}
      {!adminView && <button type="button" style={{ ...button, background: "#475569" }} onClick={connectAllMyDevices} disabled={connectAllBusy || loading}><ShieldCheck size={15}/>{connectAllBusy ? "Checking connections…" : "Connect All My Devices"}</button>}
      <Link to="/account">Account settings</Link>
    </div>

    {showConnectWizard && <div role="presentation" style={{ position: 'fixed', inset: 0, zIndex: 1000, background: 'rgba(15,23,42,.55)', display: 'grid', placeItems: 'center', padding: 16 }} onMouseDown={event => { if (event.target === event.currentTarget && !connectBusy) setShowConnectWizard(false) }}>
      <section role="dialog" aria-modal="true" aria-labelledby="universal-connect-title" style={{ ...card, width: 'min(560px, 100%)', maxHeight: '90vh', overflowY: 'auto', margin: 0, boxShadow: '0 24px 80px rgba(0,0,0,.25)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
          <h2 id="universal-connect-title" style={{ margin: 0 }}>Connect a device</h2>
          <button type="button" style={{ ...button, background: '#475569' }} disabled={connectBusy} onClick={() => setShowConnectWizard(false)}>Close</button>
        </div>
        <p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.5 }}>Connect in a few steps: Shopnoltd suggests this device's name and OS, creates a secure one-time pairing, then guides you through the installer. Run and approve the installer on the target device; it connects over outbound HTTPS from any network. Your account owns the registration.</p>
        <form onSubmit={startUniversalConnect} style={{ display: 'grid', gap: 12 }}>
          <label style={{ display: 'grid', gap: 5, fontSize: 13 }}>Device name <span style={{ color: '#64748b', fontWeight: 400 }}>· suggested automatically</span>
            <input autoFocus required maxLength={80} style={input} value={connectName} onChange={event => setConnectName(event.target.value)} placeholder="Detected device name"/>
          </label>
          <label style={{ display: 'grid', gap: 5, fontSize: 13 }}>Target operating system
            <select style={input} value={connectPlatform} onChange={event => setConnectPlatform(event.target.value)} disabled={connectBusy}>
              <option value="windows">Windows</option>
              <option value="linux">Linux / WSL (systemd)</option>
              <option value="macos">macOS</option>
              <option value="android">Android / Termux (experimental)</option>
              <option value="ios">iPhone / iPad (profile only)</option>
              <option value="browser">Browser profile (extension presence)</option>
              <option value="other">Other (profile only)</option>
            </select>
          </label>
          <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 9, padding: 11, color: '#475569', fontSize: 12 }}>
            This browser detected <b>{clientProfile.os}</b> and suggested a device name. The installed agent will report the real hostname and OS. If connecting another device, choose its OS below and edit the name.
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
            <button type="button" style={{ ...button, background: '#475569' }} disabled={connectBusy} onClick={() => setShowConnectWizard(false)}>Cancel</button>
            <button type="submit" style={button} disabled={connectBusy || !connectName.trim()}>{connectBusy ? 'Creating secure connection…' : 'Register & Pair Device'}</button>
          </div>
        </form>
      </section>
    </div>}
    <section style={{ ...card, background: '#f8fafc' }} aria-label="Detected client compatibility"><b>Detected this browser</b><div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 8, marginTop: 8, fontSize: 13 }}><span>OS: {clientProfile.os}</span><span>Browser: {clientProfile.browser} {clientProfile.browserVersion}</span><span>OS version: {clientProfile.osVersion}</span><span>Architecture: {clientProfile.architecture}</span></div><p style={{ margin: '8px 0 0', color: '#64748b', fontSize: 12 }}>Browser detection is advisory only. The installed agent reports the authoritative OS version and CPU architecture. TV, iOS, browser and Render profiles do not get native host installers until their dedicated integrations exist.</p></section>
    {error && <div role="alert" style={{ ...card, borderColor: '#fecaca', color: '#991b1b' }}>{error}</div>}
    {notice && <div role="status" style={{ ...card, borderColor: '#bbf7d0', color: '#166534' }}>{notice}</div>}
    {windowsBootstrap && <div style={{ ...card, borderColor: '#93c5fd' }}><b>One-click Windows setup</b><p style={{ color: '#64748b', fontSize: 13 }}>Prepared for {windowsBootstrap.name || 'Windows PC'}. Download this one-time setup file, open it on the target PC, and approve Windows UAC. No pairing code or terminal command needs to be copied.</p><button type="button" style={button} onClick={downloadWindowsBootstrap}>Download Windows setup file</button><button type="button" style={{ ...button, marginLeft: 8, background: '#475569' }} onClick={() => setWindowsBootstrap(null)}>Dismiss</button></div>}
    {tokenResult && <div style={{ ...card, borderColor: '#93c5fd' }}>
      <b>{tokenResult.startsWith('http') ? 'Single-use device invitation' : enrollmentDevice?.platform === 'browser' ? 'One-time Browser Extension pairing code' : 'One-time device pairing code'}</b>
      {!tokenResult.startsWith('http') && enrollmentDevice && <p style={{ margin: '6px 0 0', color: '#334155', fontSize: 13 }}><strong>Target device:</strong> {enrollmentDevice.name || 'Unnamed device'} · {String(enrollmentDevice.platform || 'unknown').toUpperCase()} · ID: <code>{enrollmentDevice.id}</code></p>}
      <p style={{ color: '#64748b', fontSize: 13 }}>{tokenResult.startsWith('http') ? 'This single-use invitation expires at the time shown by the invitation service. Share it only with the intended Shopnoltd user.' : 'This pairing code expires in 10 minutes, is valid for this device and platform only, and can be used once. Keep it private; the local installer exchanges it directly over HTTPS.'}</p>
      <code aria-label={showTokenResult ? 'Sensitive one-time credential' : 'Hidden sensitive one-time credential'} style={{ display: 'block', overflowWrap: 'anywhere', padding: 10, background: '#f1f5f9', borderRadius: 8, filter: showTokenResult ? 'none' : 'blur(6px)', userSelect: showTokenResult ? 'text' : 'none' }}>{tokenResult}</code>
      <button type="button" style={{ ...button, marginTop: 10 }} onClick={() => copy(tokenResult)}><Copy size={15}/> Copy</button>
      <button type="button" style={{ ...button, marginTop: 10, marginLeft: 8, background: '#475569' }} onClick={() => setShowTokenResult(value => !value)}>{showTokenResult ? 'Hide code' : 'Reveal code'}</button>
      <button type="button" style={{ ...button, marginTop: 10, marginLeft: 8, background: '#475569' }} onClick={() => { setTokenResult(''); setEnrollmentDevice(null); setShowTokenResult(false) }}>Dismiss</button>
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'browser' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Browser Profile Presence · Separate from Agent Browser</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>This one-time pairing reports browser-profile presence only; it does not connect the AI Agent to your tabs. For live browser automation, install the Shopnoltd Agent Browser extension from Automation Center, open AI Workspace, and use Connect Chrome / Edge. The Agent can only use tabs you open or explicitly attach and site permissions you grant.</p>
        <p style={{ color: '#64748b', fontSize: 12 }}>{enrollmentDevice?.sessionMode === 'renewable' ? 'Unlimited mode: the extension renews the 12-hour rolling lease while it is running and sending heartbeats. If the browser stays offline for 12 hours, the session expires. You can revoke it here at any time.' : 'Fixed mode: the session expires after 12 hours. You can revoke it here at any time.'} This is a connection/presence test, not remote browser control.</p>
      </div>}
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'windows' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Auto Connect · Windows</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>On the target Windows PC, open PowerShell as Administrator and run the copied command. The installer downloads the approved outbound-only agent and a SHA-256-verified portable Python runtime if Python 3 is not already available. It asks for this one-time pairing code through a hidden prompt, locks down its credential file and starts at user logon.</p>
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

    <div style={{ display: 'flex', gap: 8, alignItems: 'center', margin: '18px 0 12px', color: '#475569' }}><ShieldCheck size={17}/><b>{error ? 'Device registry status unavailable' : `${devices.length} ${adminView ? 'registered devices across Shopnoltd' : 'devices available to your account'}`}</b></div>
    {loading ? <div style={card}>Loading devices…</div> : error && !devices.length ? <div style={card}><h2 style={{ marginTop: 0 }}>Device registry unavailable</h2><p style={{ color: '#64748b' }}>Shopnoltd could not load the account-owned device registry, so the current device count is unknown. This does not mean your account has no devices. No device was created, removed or paired by this failed read. Restore the registry connection, then select Refresh.</p></div> : devices.length ? devices.map(device => <DeviceCard key={device.id} device={device} admin={adminView} onDelete={deleteDevice} onShare={shareDevice} onAutoConnect={createPairing} onBrowserPair={createBrowserPairing} onBrowserRevoke={revokeBrowserSession} onConnect={connectDevice}/>) : <div style={card}><h2 style={{ marginTop: 0 }}>No devices registered</h2><p style={{ color: '#64748b' }}>Add a device above to create its account-owned enrollment record. An agent must be installed separately before the device can report online.</p></div>}
    <p style={{ color: '#64748b', fontSize: 12, lineHeight: 1.6 }}>Security: ownership is assigned by the authenticated gateway, not by browser-supplied user IDs. Remote control is available only after a device agent is enrolled and linked. Android Termux enrollment is experimental and limited to heartbeat, network inventory and approved diagnostics; it does not provide screen control. iOS native-agent support is not yet available. Desktop remote screen access requires a separately authorized MeshCentral agent.</p>
  </main>
}
