import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw, Monitor, Plus, Trash2, Copy, ShieldCheck, ExternalLink } from 'lucide-react'
import { tryRefresh } from '../lib/tokenRefresh'
import { decodeToken, isPlatformAdmin } from '../lib/jwt'
import DeviceControlWorkspace from '../components/DeviceControlWorkspace'

const API = 'https://devices.shopnoltd.dpdns.org'
const PLATFORM_API = import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_PLATFORM_API_URL || 'https://api.shopnoltd.dpdns.org'
async function searchPlatformUsers(query) {
  const token = localStorage.getItem('shopno_token')
  if (!token) throw new Error('Please sign in.')
  const response = await fetch(PLATFORM_API + '/api/v1/users?limit=50&offset=0&q=' + encodeURIComponent(query), { headers: { Authorization: 'Bearer ' + token } })
  const data = await response.json()
  if (!response.ok || !Array.isArray(data)) throw new Error(data?.detail || 'User directory unavailable')
  return data
}
const shell = { maxWidth: 1180, margin: '0 auto', padding: '28px 16px 80px', fontFamily: 'system-ui, sans-serif', color: '#172033' }
const card = { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, padding: 18, marginBottom: 14 }
const button = { display: 'inline-flex', alignItems: 'center', gap: 7, border: 0, borderRadius: 8, padding: '9px 12px', background: '#0f172a', color: '#fff', cursor: 'pointer', fontWeight: 650 }
const input = { padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, minWidth: 0, font: 'inherit' }

const AGENT_RAW = 'https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/main/platform/remote-device/executor'
const ADB_BRIDGE_RAW = 'https://raw.githubusercontent.com/asaduzzamanbheramara-prog/shopnoltd/bfd916f2d833547e46b192d50c5b97ee3d3f6f58/platform/remote-device/executor'
function androidAdbBridgeCommand(deviceId) {
  return 'd="$HOME/shopnoltd-adb-bridge"; mkdir -p "$d" && curl -fsSL "' + ADB_BRIDGE_RAW + '/agent.py" -o "$d/agent.py" && curl -fsSL "' + ADB_BRIDGE_RAW + '/adb_bridge.py" -o "$d/adb_bridge.py" && curl -fsSL "' + ADB_BRIDGE_RAW + '/install-adb-bridge.sh" -o "$d/install-adb-bridge.sh" && chmod 700 "$d/install-adb-bridge.sh" && SHOPNOLTD_ADB_PATH="/mnt/d/Shopnoltd-Tools/platform-tools/adb.exe" SHOPNOLTD_ADB_SERIAL="192.168.0.101:33461" bash "$d/install-adb-bridge.sh"'
}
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
  return 'd="$HOME/shopnoltd-device-installer"; mkdir -p "$d" && curl -fsSL "' + AGENT_RAW + '/install-macos.sh" -o "$d/install-macos.sh" && chmod 700 "$d/install-macos.sh" && bash "$d/install-macos.sh" "' + deviceId + '" "https://devices.shopnoltd.dpdns.org"'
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

function DeviceCard({ device, admin, currentSubject, onDelete, onShare, onAutoConnect, onAdbBridge, onConnect, request, clientOs }) {
  const [busy, setBusy] = useState(false)
  const [controlOpen, setControlOpen] = useState(false)
  const platform = String(device.platform || '').toLowerCase()
  const mobile = ['android', 'ios', 'termux'].includes(platform)
  const supported = ['windows', 'linux', 'macos', 'android', 'termux'].includes(platform)
  const browserExtensionSupported = ['chrome', 'edge'].includes(platform)
  const browserExtensionExperimental = ['brave', 'opera'].includes(platform)
  const browserInventoryOnly = ['firefox', 'safari', 'browser'].includes(platform)
  const profileOnly = ['android_tv', 'tizen_tv', 'webos_tv', 'roku_tv', 'ios', 'render_service', 'other'].includes(platform)
  return <article style={card}>
    <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', flexWrap: 'wrap' }}>
      <Monitor size={22} color="#0369a1" />
      <div style={{ flex: 1, minWidth: 180 }}>
        <h2 style={{ margin: 0, fontSize: 18 }}>{device.name || 'Unnamed device'}</h2>
        <div style={{ color: '#64748b', fontSize: 13, marginTop: 4 }}>{device.platform || 'Unknown platform'} · Executor: {device.executor_enabled ? (device.status === 'online' ? 'online · heartbeat fresh' : 'offline · heartbeat stale') : 'not enrolled'}</div>
      </div>
      <span style={{ borderRadius: 20, padding: '4px 9px', background: device.executor_enabled && device.status === 'online' ? '#dcfce7' : '#f1f5f9', color: '#334155', fontSize: 12 }}>{device.executor_enabled ? (device.status === 'online' ? 'Executor online' : 'Executor offline') : browserExtensionSupported ? 'Browser extension required' : browserExtensionExperimental ? 'Experimental browser extension' : browserInventoryOnly || profileOnly ? 'Inventory profile only' : supported ? 'Pairing required' : 'Adapter not available'}</span>
    </div>
    <dl style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 9, margin: '16px 0', fontSize: 13 }}>
      <div><dt style={{ color: '#64748b' }}>Device ID</dt><dd style={{ margin: '3px 0', overflowWrap: 'anywhere' }}>{device.id}</dd></div>
      {admin && <div><dt style={{ color: '#64748b' }}>Owner subject</dt><dd style={{ margin: '3px 0', overflowWrap: 'anywhere' }}>{device.owner_id || 'Unavailable'}</dd></div>}
      <div><dt style={{ color: '#64748b' }}>Hostname</dt><dd style={{ margin: '3px 0' }}>{device.hostname || 'Not reported'}</dd></div>
      <div><dt style={{ color: '#64748b' }}>MeshCentral</dt><dd style={{ margin: '3px 0' }}>{mobile ? 'Screen control unavailable on mobile' : device.meshcentral_node_id ? 'Linked' : 'Not linked'}</dd></div>
    </dl>
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      {(!device.shared_access || admin) && !device.executor_enabled && supported && (platform !== 'android' || clientOs === 'Android') && <button type="button" style={button} disabled={busy} onClick={async () => { setBusy(true); try { await onAutoConnect(device) } finally { setBusy(false) } }}>{admin ? 'Provision device agent' : 'Auto Connect'}</button>}
      {!admin && !device.shared_access && !device.executor_enabled && platform === 'android' && <button type="button" style={{ ...button, background: '#0369a1' }} disabled={busy} onClick={async () => { setBusy(true); try { await onAdbBridge(device) } finally { setBusy(false) } }}>Pair via trusted PC (ADB)</button>}
      {!admin && !device.shared_access && !device.executor_enabled && !supported && <span style={{ color: '#64748b', fontSize: 12, alignSelf: 'center' }}>{browserExtensionSupported ? 'Install the Shopnoltd extension, enable it locally and pair this browser' : browserExtensionExperimental ? 'Experimental Chromium extension: install, enable and owner-pair; validate on this browser before relying on it' : browserInventoryOnly ? 'This browser is inventory-only; Firefox and Safari adapters are not available yet' : profileOnly ? 'This profile is registered, but a platform-specific control adapter is not available yet' : 'No compatible device agent is available for this platform'}</span>}
      {(!device.shared_access || admin) && <button type="button" style={{ ...button, background: '#334155' }} onClick={() => onShare(device)}>{admin ? 'Invite user to device' : 'Share device'}</button>}
      <button type="button" style={{ ...button, background: '#0369a1' }} onClick={() => setControlOpen(value => !value)}><Monitor size={15}/> {controlOpen ? 'Close Control' : 'Open Control'}</button>
      {device.meshcentral_node_id && !mobile && <button type="button" style={{ ...button, background: '#475569' }} onClick={() => onConnect(device)}><ExternalLink size={15}/> MeshCentral</button>}
      {!device.shared_access && <button type="button" style={{ ...button, background: '#b91c1c' }} onClick={() => onDelete(device)}><Trash2 size={15}/> {admin ? 'Revoke device' : 'Remove device'}</button>}
    </div>
    {controlOpen && <DeviceControlWorkspace device={device} request={request} canStartBrowserSession={!device.shared_access && !!currentSubject && device.owner_id === currentSubject} canControlLocalBrowser={!device.shared_access && !!currentSubject && device.owner_id === currentSubject} onClose={() => setControlOpen(false)} onConnect={onConnect}/>}
  </article>
}

export default function Devices({ admin = false }) {
  const platformAdmin = isPlatformAdmin()
  const tokenPayload = decodeToken(localStorage.getItem('shopno_token') || '')
  const currentSubject = typeof tokenPayload?.sub === 'string' ? tokenPayload.sub : ''
  const adminView = admin && platformAdmin
  const [devices, setDevices] = useState([])
  const [name, setName] = useState('')
  const [ownerSubject, setOwnerSubject] = useState('')
  const [ownerSearch, setOwnerSearch] = useState('')
  const [ownerOptions, setOwnerOptions] = useState([])
  const [platform, setPlatform] = useState('windows')
  const [clientProfile, setClientProfile] = useState({ os: 'Unknown', osVersion: 'Not reported', browser: 'Unknown', browserVersion: 'Not reported', architecture: 'Browser cannot reliably report this' })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tokenResult, setTokenResult] = useState('')
  const [enrollmentDevice, setEnrollmentDevice] = useState(null)

  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true)
    setError('')
    try {
      const result = await request('/api/devices')
      setDevices(Array.isArray(result) ? result : [])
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

  async function findOwnerUsers() {
    try { const users = await searchPlatformUsers(ownerSearch.trim()); setOwnerOptions(users.filter(user => user && user.sub).slice(0, 50)) }
    catch (e) { setError('Unable to search users: ' + e.message); setOwnerOptions([]) }
  }

  async function addDevice(event) {
    event.preventDefault(); setError(''); setNotice(''); setTokenResult(''); setEnrollmentDevice(null)
    if (!name.trim()) return setError('Enter a name for this device.')
    try {
      await request('/api/devices', { method: 'POST', body: JSON.stringify({ name: name.trim(), platform, ...(adminView && ownerSubject.trim() ? { owner_id: ownerSubject.trim() } : {}) }) })
      setNotice('Device registered. Select Auto Connect on its card to create a one-time pairing code for the target device.')
      setName('')
      setOwnerSubject('')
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
    const expectedClient = { windows: 'Windows', linux: 'Linux', macos: 'macOS', android: 'Android', termux: 'Android' }[platform]
    if (!adminView && expectedClient && clientProfile.os !== 'Unknown' && clientProfile.os !== expectedClient) { setError(`This browser is running on ${clientProfile.os}, but this device profile is ${platform}. Create a separate ${clientProfile.os} profile for this physical device. No pairing grant was generated.`); return }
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

  async function createAndroidAdbPairing(device) {
    if (!adminView && device.owner_id !== currentSubject) { setError('Only the registered device owner can authorize this Android ADB bridge.'); return }
    if (String(device.platform || '').toLowerCase() !== 'android' || device.executor_enabled) { setError('Select an unenrolled Android device profile.'); return }
    if (!/^[A-Za-z0-9_-]{10,100}$/.test(String(device.id || ''))) { setError('Device ID format is invalid; refresh the device list.'); return }
    try {
      const result = await request('/api/devices/' + encodeURIComponent(device.id) + '/pairing', {
        method: 'POST',
        body: JSON.stringify({ platform: 'android' }),
      })
      setTokenResult(result.pairing_secret || '')
      setEnrollmentDevice({ id: device.id, name: device.name, platform: 'android', connection: 'adb-bridge' })
      setNotice('Owner-authorized PC-to-Android pairing created. The one-time code expires in 10 minutes and is exchanged directly by the trusted PC installer.')
    } catch (e) { setError(e.message) }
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
      <Link to="/account">Account settings</Link>
    </div>

    <section style={{ ...card, background: '#f8fafc' }} aria-label="Detected client compatibility"><b>Detected this browser</b><div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 8, marginTop: 8, fontSize: 13 }}><span>OS: {clientProfile.os}</span><span>Browser: {clientProfile.browser} {clientProfile.browserVersion}</span><span>OS version: {clientProfile.osVersion}</span><span>Architecture: {clientProfile.architecture}</span></div><p style={{ margin: '8px 0 0', color: '#64748b', fontSize: 12 }}>Browser detection is advisory only. The installed agent reports the authoritative OS version and CPU architecture. TV and iOS profiles are inventory-only; Firefox and Safari are not yet supported by the extension. Chromium browser profiles use a separate, user-consented local extension. Render uses provider APIs.</p></section>
    {error && <div role="alert" style={{ ...card, borderColor: '#fecaca', color: '#991b1b' }}>{error}</div>}
    {notice && <div role="status" style={{ ...card, borderColor: '#bbf7d0', color: '#166534' }}>{notice}</div>}
    {tokenResult && <div style={{ ...card, borderColor: '#93c5fd' }}>
      <b>{tokenResult.startsWith('http') ? 'Single-use device invitation' : 'One-time device pairing code'}</b>
      <p style={{ color: '#64748b', fontSize: 13 }}>{tokenResult.startsWith('http') ? 'This single-use invitation expires at the time shown by the invitation service. Share it only with the intended Shopnoltd user.' : 'This pairing code expires in 10 minutes, is valid for this device and platform only, and can be used once. Keep it private; the local installer exchanges it directly over HTTPS.'}</p>
      <code style={{ display: 'block', overflowWrap: 'anywhere', padding: 10, background: '#f1f5f9', borderRadius: 8 }}>{tokenResult}</code>
      <button type="button" style={{ ...button, marginTop: 10 }} onClick={() => copy(tokenResult)}><Copy size={15}/> Copy</button>
      <button type="button" style={{ ...button, marginTop: 10, marginLeft: 8, background: '#475569' }} onClick={() => { setTokenResult(''); setEnrollmentDevice(null) }}>Hide</button>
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
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'android' && enrollmentDevice?.connection === 'adb-bridge' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Android ADB Bridge - Trusted PC-2</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>On PC-2, open WSL Ubuntu and run the copied setup command. It downloads the bridge from this PR branch, asks for the Android device ID, exact ADB serial and one-time pairing code using hidden input, exchanges the code with Shopnoltd over HTTPS, and stores the resulting executor credential with owner-only permissions.</p>
        <button type="button" style={button} onClick={() => copy(androidAdbBridgeCommand(enrollmentDevice.id))}><Copy size={15}/> Copy PC-2 ADB bridge setup command</button>
        <p style={{ color: '#64748b', fontSize: 12 }}>Uses the already verified official Platform Tools path and current Realme 35 ADB serial. Diagnostics only: screen streaming, touch input, shell and file transfer remain disabled.</p>
      </div>}
      {String(enrollmentDevice?.platform || '').toLowerCase() === 'android' && enrollmentDevice?.connection !== 'adb-bridge' && <div style={{ marginTop: 16, borderTop: '1px solid #e2e8f0', paddingTop: 14 }}>
        <h3 style={{ margin: '0 0 6px' }}>Auto Connect · Android / Termux</h3>
        <p style={{ color: '#64748b', fontSize: 13 }}>Install and open <a href="https://f-droid.org/packages/com.termux/" target="_blank" rel="noopener noreferrer">Termux from F-Droid</a> on the Realme phone, then run the copied command there. The lightweight agent installs Python, asks for this pairing code through a hidden prompt and starts outbound heartbeat/network diagnostics.</p>
        <button type="button" style={button} onClick={() => copy(androidAutoConnectCommand(enrollmentDevice.id))}><Copy size={15}/> Copy Android / Termux setup command</button>
        <p style={{ color: '#64748b', fontSize: 12 }}>For restart after reboot, install Termux:Boot and allow Termux background activity in Android battery settings. This experimental agent does not capture or control the phone screen.</p>
      </div>}
    </div>}

    <form onSubmit={addDevice} style={{ ...card, display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 10, alignItems: 'end' }}>
      <label style={{ display: 'grid', gap: 5, fontSize: 13 }}>Device name<input style={input} value={name} onChange={e => setName(e.target.value)} placeholder="e.g. My Windows PC" maxLength={80}/></label>
      {adminView && <div style={{ display: 'grid', gap: 5, fontSize: 13 }}><label>Assign to user</label><input style={input} value={ownerSearch} onChange={e => setOwnerSearch(e.target.value)} placeholder="Search name or email"/><button type="button" style={button} onClick={findOwnerUsers}>Find user</button><select style={input} value={ownerSubject} onChange={e => setOwnerSubject(e.target.value)}><option value="">Assign to admin account</option>{ownerOptions.map(user => <option key={user.sub} value={user.sub}>{user.name || user.email || user.sub}</option>)}</select></div>}
      <label style={{ display: 'grid', gap: 5, fontSize: 13 }}>Platform<select style={input} value={platform} onChange={e => setPlatform(e.target.value)}><option value="windows">Windows</option><option value="linux">Linux / WSL (systemd)</option><option value="macos">macOS</option><option value="android">Android phone / tablet</option><option value="android_tv">Android TV / Google TV (profile only)</option><option value="tizen_tv">Samsung Tizen TV (profile only)</option><option value="webos_tv">LG webOS TV (profile only)</option><option value="roku_tv">Roku TV (profile only)</option><option value="ios">iPhone / iPad (profile only)</option><option value="chrome">Google Chrome (local extension)</option><option value="edge">Microsoft Edge (local extension)</option><option value="firefox">Mozilla Firefox (inventory only)</option><option value="safari">Apple Safari (inventory only)</option><option value="brave">Brave Browser (experimental local extension)</option><option value="opera">Opera Browser (experimental local extension)</option><option value="browser">Other browser profile (inventory only)</option><option value="render_service">Render cloud service</option><option value="other">Other</option></select></label>
      <button type="submit" style={button}><Plus size={16}/> Connect Device</button>
    </form>

    <div style={{ display: 'flex', gap: 8, alignItems: 'center', margin: '18px 0 12px', color: '#475569' }}><ShieldCheck size={17}/><b>{devices.length} {adminView ? 'registered devices across Shopnoltd' : 'devices available to your account'}</b></div>
    {loading ? <div style={card}>Loading devices…</div> : devices.length ? devices.map(device => <DeviceCard key={device.id} device={device} admin={adminView} currentSubject={currentSubject} onDelete={deleteDevice} onShare={shareDevice} onAutoConnect={createPairing} onAdbBridge={createAndroidAdbPairing} onConnect={connectDevice} request={request} clientOs={clientProfile.os}/>) : <div style={card}><h2 style={{ marginTop: 0 }}>No devices registered</h2><p style={{ color: '#64748b' }}>Add a device above to create its account-owned enrollment record. An agent must be installed separately before the device can report online.</p></div>}
    <p style={{ color: '#64748b', fontSize: 12, lineHeight: 1.6 }}>Security: ownership is assigned by the authenticated gateway, not by browser-supplied user IDs. Remote control is available only after a device agent is enrolled and linked. Android Termux enrollment is experimental and limited to heartbeat, network inventory and approved diagnostics; it does not provide screen control. iOS native-agent support is not yet available. Desktop remote screen access requires a separately authorized MeshCentral agent.</p>
  </main>
}
