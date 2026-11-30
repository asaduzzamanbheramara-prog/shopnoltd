import { useEffect, useRef, useState } from 'react'
import { Activity, Monitor, ShieldCheck, RefreshCw, X, Play, AlertCircle } from 'lucide-react'

const panel = { marginTop: 16, padding: 16, border: '1px solid #cbd5e1', borderRadius: 12, background: '#f8fafc' }
const action = { display: 'inline-flex', alignItems: 'center', gap: 7, border: 0, borderRadius: 8, padding: '8px 11px', background: '#0f172a', color: '#fff', cursor: 'pointer', fontWeight: 600 }
const muted = { color: '#64748b', fontSize: 13 }

const OPERATION_LABELS = {
  'system.info': 'System profile',
  'android.info': 'Android device details',
  'android.battery': 'Android battery',
  'android.network': 'Android network interfaces',
  'android.storage': 'Android data storage',
  'windows.info': 'Windows details',
  'disk.status': 'Disk usage',
  'memory.status': 'Memory usage',
  'shopnoltd.health': 'Shopnoltd health',
  'remote-device.status': 'Remote services health',
  'wsl.info': 'WSL status',
  'k3s.info': 'K3s nodes',
  'k8s.pods': 'Kubernetes pods',
  'k8s.services': 'Kubernetes services',
  'git.status': 'Git working tree',
}

export default function DeviceControlWorkspace({ device, request, canStartBrowserSession = false, canControlLocalBrowser = false, onClose, onConnect }) {
  const [workspace, setWorkspace] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [jobStatus, setJobStatus] = useState('')
  const [browserEnabled, setBrowserEnabled] = useState(false)
  const [browserRuntime, setBrowserRuntime] = useState('')
  const [browserTabs, setBrowserTabs] = useState([])
  const [browserScreen, setBrowserScreen] = useState('')
  const [browserSelector, setBrowserSelector] = useState('')
  const [browserValue, setBrowserValue] = useState('')
  const [browserUrl, setBrowserUrl] = useState('')
  const [browserError, setBrowserError] = useState('')
  const [browserExtensionIdInput, setBrowserExtensionIdInput] = useState(import.meta.env.VITE_SHOPNOLTD_BROWSER_EXTENSION_ID || '')
  const [remoteBrowserStatus, setRemoteBrowserStatus] = useState('')
  const [remoteBrowserSocket, setRemoteBrowserSocket] = useState(null)
  const remoteBrowserSocketRef = useRef(null)
  const [remoteBrowserSessionId, setRemoteBrowserSessionId] = useState('')
  const [remoteBrowserSessions, setRemoteBrowserSessions] = useState([])
  const [remoteBrowserAudit, setRemoteBrowserAudit] = useState([])

  async function load() {
    setLoading(true)
    setError('')
    try {
      const data = await request('/api/devices/' + encodeURIComponent(device.id) + '/workspace')
      setWorkspace(data)
    } catch (e) { setError(e.message) }
    finally { setLoading(false) }
  }

  useEffect(() => { load() }, [device.id])

  useEffect(() => () => {
    if (remoteBrowserSocket && remoteBrowserSocket.readyState < WebSocket.CLOSING) {
      remoteBrowserSocket.close(1000, 'workspace closed or device changed')
    }
  }, [device.id, remoteBrowserSocket])

  async function run(operation) {
    setBusy(operation)
    setError('')
    setResult(null)
    setJobStatus('Submitting approved diagnostic…')
    try {
      const created = await request('/api/devices/' + encodeURIComponent(device.id) + '/jobs', {
        method: 'POST', body: JSON.stringify({ operation }),
      })
      let job = created
      for (let attempt = 0; attempt < 30; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 1500))
        job = await request('/api/devices/' + encodeURIComponent(device.id) + '/jobs/' + encodeURIComponent(created.job_id))
        setJobStatus('Job status: ' + job.status)
        if (['completed', 'failed', 'cancelled'].includes(job.status)) break
      }
      if (job.status === 'completed') setResult(job.result)
      else if (job.status === 'queued' || job.status === 'running') setError('The device has not returned the result yet. Refresh the workspace and try again later.')
      else setError(job.result?.error || job.error || 'The device job did not complete.')
    } catch (e) { setError(e.message) }
    finally { setBusy(''); setJobStatus('') }
  }

  const browserExtensionId = browserExtensionIdInput.trim()
  const browserRequest = async (type, payload = {}) => {
    if (!canControlLocalBrowser) throw new Error('Only the device owner can control this browser locally. Use an owner-consented remote session instead.')
    if (!browserExtensionId) throw new Error('The Shopnoltd browser extension ID is not configured in this portal build.')
    const runtime = window.chrome?.runtime
    if (!runtime?.sendMessage) throw new Error('Install the Shopnoltd Browser Control extension in a supported Chromium browser (Chrome, Edge, Brave or Opera) first.')
    const response = await runtime.sendMessage(browserExtensionId, { type, ...payload })
    if (response?.error) throw new Error(response.error)
    return response
  }
  const sendRemoteBrowserCommand = (type, payload = {}) => {
    if (!remoteBrowserSocket || remoteBrowserSocket.readyState !== WebSocket.OPEN) throw new Error('Remote browser session is not connected.')
    remoteBrowserSocket.send(JSON.stringify({ type, request_id: String(Date.now()) + '-' + Math.random().toString(16).slice(2), ...payload }))
  }
  const openBrowserViewer = async sessionId => {
    const ticket = await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-sessions/' + encodeURIComponent(sessionId) + '/viewer-ticket', { method: 'POST' })
    const viewer = new WebSocket('wss://devices.shopnoltd.dpdns.org' + ticket.viewer_ws_path, ['shopnoltd-viewer', ticket.ticket])
    setRemoteBrowserSessionId(sessionId)
    remoteBrowserSocketRef.current = viewer
    setRemoteBrowserSocket(viewer)
    viewer.onopen = () => {
      setRemoteBrowserStatus('Remote browser connected. Local user consent is active.')
      viewer.send(JSON.stringify({ type: 'status', request_id: 'status-' + Date.now() }))
      viewer.send(JSON.stringify({ type: 'tabs.list', request_id: 'tabs-' + Date.now() }))
    }
    viewer.onmessage = event => {
      if (remoteBrowserSocketRef.current !== viewer) return
      try {
        const message = JSON.parse(event.data)
        if (message.type === 'error') { setBrowserError(message.error || 'Remote browser command failed.'); return }
        if (message.type === 'command.result') {
          if (message.command_type === 'tabs.list') setBrowserTabs(message.result?.tabs || [])
          if (message.command_type === 'status') { setBrowserEnabled(message.result?.enabled === true); setBrowserRuntime(message.result?.browser || '') }
          if (message.command_type === 'screen.capture') setBrowserScreen(message.result?.dataUrl || '')
          if (['tab.activate', 'tab.click', 'tab.type', 'tab.navigate'].includes(message.command_type) && viewer.readyState === WebSocket.OPEN) viewer.send(JSON.stringify({ type: 'tabs.list', request_id: 'tabs-' + Date.now() }))
        }
        if (message.type === 'agent.connected') setRemoteBrowserStatus('Remote browser agent is online.')
        if (message.type === 'agent.disconnected') { setRemoteBrowserStatus('The owner-paired browser agent disconnected.'); setBrowserEnabled(false) }
        if (message.type === 'session.closed') { setRemoteBrowserStatus('Remote browser session was revoked.'); setRemoteBrowserSocket(null); setRemoteBrowserSessionId('') }
      } catch { setBrowserError('Invalid response from remote browser.') }
    }
    viewer.onerror = () => { if (remoteBrowserSocketRef.current === viewer) setBrowserError('Remote browser viewer connection failed.') }
    viewer.onclose = () => {
      if (remoteBrowserSocketRef.current !== viewer) return
      remoteBrowserSocketRef.current = null
      setRemoteBrowserSocket(null)
      setRemoteBrowserSessionId('')
      setBrowserEnabled(false)
      setBrowserTabs([])
      setBrowserScreen('')
      setRemoteBrowserStatus('Remote browser disconnected.')
    }
  }
  const startRemoteBrowserSession = async () => {
    setBrowserError('')
    setRemoteBrowserStatus('Requesting a consent-based browser session…')
    try {
      if (!browserExtensionId) throw new Error('The Shopnoltd browser extension ID is not configured in this portal build.')
      const runtime = window.chrome?.runtime
      if (!runtime?.sendMessage) throw new Error('Install the Shopnoltd Browser Control extension in Chrome or Edge first.')
      const created = await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-sessions', { method: 'POST' })
      const gatewayWs = 'wss://devices.shopnoltd.dpdns.org/api/browser-agent/ws/' + encodeURIComponent(created.session_id)
      const paired = await runtime.sendMessage(browserExtensionId, { type: 'broker.connect', sessionId: created.session_id, agentToken: created.agent_token, gatewayUrl: gatewayWs })
      if (paired?.error || paired?.connected !== true) {
        await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-sessions/' + encodeURIComponent(created.session_id), { method: 'DELETE' }).catch(() => {})
        throw new Error(paired?.error || 'Browser extension did not connect to the session broker.')
      }
      await openBrowserViewer(created.session_id)
      await listRemoteBrowserSessions()
    } catch (e) {
      setBrowserError(e.message)
      setRemoteBrowserStatus('')
    }
  }
  const listRemoteBrowserSessions = async () => {
    try {
      const sessions = await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-sessions')
      setRemoteBrowserSessions(Array.isArray(sessions) ? sessions : [])
    } catch (e) { setBrowserError(e.message) }
  }
  const loadRemoteBrowserAudit = async sessionId => {
    try {
      const events = await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-sessions/' + encodeURIComponent(sessionId) + '/audit')
      setRemoteBrowserAudit(Array.isArray(events) ? events : [])
    } catch (e) { setBrowserError(e.message) }
  }
  const revokeListedBrowserSession = async sessionId => {
    try {
      await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-sessions/' + encodeURIComponent(sessionId), { method: 'DELETE' })
      if (remoteBrowserSessionId === sessionId) {
        if (remoteBrowserSocket) remoteBrowserSocket.close(1000, 'session revoked')
        if (remoteBrowserSocketRef.current === remoteBrowserSocket) remoteBrowserSocketRef.current = null
        setRemoteBrowserSocket(null)
        setRemoteBrowserSessionId('')
      }
      setRemoteBrowserStatus('Browser session revoked.')
      await listRemoteBrowserSessions()
    } catch (e) { setBrowserError(e.message) }
  }
  const viewRemoteBrowserSession = async sessionId => {
    setBrowserError('')
    try { await openBrowserViewer(sessionId) }
    catch (e) { setBrowserError(e.message) }
  }
  const stopRemoteBrowserSession = async () => {
    try {
      if (remoteBrowserSessionId) await request('/api/devices/' + encodeURIComponent(device.id) + '/browser-sessions/' + encodeURIComponent(remoteBrowserSessionId), { method: 'DELETE' })
      const runtime = window.chrome?.runtime
      if (browserExtensionId && runtime?.sendMessage) await runtime.sendMessage(browserExtensionId, { type: 'broker.disconnect' })
      if (remoteBrowserSocket) remoteBrowserSocket.close(1000, 'user requested disconnect')
    } catch (e) { setBrowserError(e.message) }
    remoteBrowserSocketRef.current = null
    setRemoteBrowserSocket(null)
    setRemoteBrowserSessionId('')
    setRemoteBrowserStatus('Remote browser session revoked.')
  }
  const refreshBrowser = async () => {
    if (!canControlLocalBrowser) { setBrowserEnabled(false); setBrowserError('Local extension access is available only to the device owner.'); return }
    setBrowserError('')
    try {
      const status = await browserRequest('status')
      setBrowserEnabled(status.enabled === true)
      setBrowserRuntime(status.browser || '')
      const listed = await browserRequest('tabs.list')
      setBrowserTabs(listed.tabs || [])
    } catch (e) { setBrowserEnabled(false); setBrowserError(e.message) }
  }
  const captureBrowser = async () => {
    setBrowserError('')
    try { if (remoteBrowserSocket?.readyState === WebSocket.OPEN) { sendRemoteBrowserCommand('screen.capture'); return } if (!canControlLocalBrowser) throw new Error('Connect to an owner-consented remote session before viewing this browser.'); const shot = await browserRequest('screen.capture'); setBrowserScreen(shot.dataUrl || ''); setBrowserTabs(old => old.map(t => t.id === shot.tab?.id ? { ...t, active: true, title: shot.tab.title, url: shot.tab.url } : { ...t, active: false })) }
    catch (e) { setBrowserError(e.message) }
  }
  const sendBrowserAction = async (type, payload) => {
    setBrowserError('')
    try { if (remoteBrowserSocket?.readyState === WebSocket.OPEN) { sendRemoteBrowserCommand(type, payload); return } if (!canControlLocalBrowser) throw new Error('Connect to an owner-consented remote session before controlling this browser.'); await browserRequest(type, payload); await refreshBrowser() }
    catch (e) { setBrowserError(e.message) }
  }

  useEffect(() => { if (canControlLocalBrowser && ['chrome', 'edge', 'brave', 'opera'].includes(device.platform)) refreshBrowser() }, [device.id, device.platform, canControlLocalBrowser])

  const capabilities = workspace?.capabilities || {}
  return <section style={panel} aria-label="Device control workspace">
    <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
      <div style={{ flex: 1 }}>
        <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}><Monitor size={18}/> Open Control · {device.name || device.platform}</h3>
        <div style={muted}>{device.platform} · {device.hostname || 'Hostname not reported'} · {device.status || 'status unknown'}</div>
      </div>
      <button type="button" style={{ ...action, background: '#475569' }} onClick={load} disabled={loading}><RefreshCw size={14}/> Refresh</button>
      <button type="button" style={{ ...action, background: '#64748b' }} onClick={onClose}><X size={14}/> Close</button>
    </div>
    {loading && <p style={muted}>Loading verified device capabilities…</p>}
    {error && <div role="alert" style={{ marginTop: 12, color: '#991b1b', fontSize: 13 }}><AlertCircle size={15} style={{ verticalAlign: 'middle' }}/> {error}</div>}
    {workspace && <>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 8, marginTop: 14 }}>
        {[
          ['Screen view', capabilities.screen_view],
          ['Remote input', capabilities.remote_input],
          ['Diagnostics', capabilities.diagnostics],
          ['Interactive terminal', capabilities.interactive_terminal],
          ['File manager', capabilities.file_manager],
          ['Browser tab control', capabilities.browser_tabs || browserEnabled || remoteBrowserSocket?.readyState === WebSocket.OPEN],
        ].map(([label, enabled]) => <div key={label} style={{ padding: 10, borderRadius: 8, background: '#fff', border: '1px solid #e2e8f0', fontSize: 12 }}>
          <b style={{ color: enabled ? '#166534' : '#64748b' }}>{enabled ? 'Available' : 'Not available'}</b>
          <div>{label}</div>
        </div>)}
      </div>
      {capabilities.reason && <p style={{ ...muted, marginTop: 12 }}>{capabilities.reason}</p>}
      {['chrome', 'edge', 'brave', 'opera'].includes(device.platform) && <div style={{ marginTop: 16, padding: 12, background: '#fff', border: '1px solid #cbd5e1', borderRadius: 10 }}>
        <h4 style={{ margin: '0 0 8px' }}>Browser tab workspace (Chromium-based browsers)</h4>
        <p style={muted}>The device owner pairs the local extension from Chrome or Edge; Brave and Opera are experimental Chromium-compatible targets. Admins and invited users can then discover and view owner-consented sessions. The browser user must opt in and grant each site permission; access can be revoked at any time.</p>
        {canControlLocalBrowser && <>
          <label style={{ display: 'grid', gap: 5, fontSize: 12, marginBottom: 8 }}>Browser extension ID (from the browser's extensions page)
            <input value={browserExtensionIdInput} onChange={e => setBrowserExtensionIdInput(e.target.value.trim())} placeholder="Paste the Shopnoltd extension ID" style={{ padding: 8, border: '1px solid #cbd5e1', borderRadius: 6 }}/>
          </label>
        </>}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {canControlLocalBrowser && <>
            <button type="button" style={action} onClick={refreshBrowser}>Connect local extension</button>
            {canStartBrowserSession && <button type="button" style={{ ...action, background: '#0f766e' }} onClick={startRemoteBrowserSession} disabled={!!remoteBrowserSocket}>Pair this browser as the device agent</button>}
          </>}
          {(canControlLocalBrowser || remoteBrowserSocket) && <button type="button" style={{ ...action, background: '#0369a1' }} disabled={!canControlLocalBrowser && remoteBrowserSocket?.readyState !== WebSocket.OPEN} onClick={captureBrowser}>Capture active tab</button>}
          <button type="button" style={{ ...action, background: '#475569' }} onClick={listRemoteBrowserSessions}>Find active user sessions</button>
          {remoteBrowserSocket && <button type="button" style={{ ...action, background: '#b91c1c' }} onClick={stopRemoteBrowserSession}>Revoke remote session</button>}
        </div>
        {!canControlLocalBrowser && <p style={muted}>Local extension controls are hidden. This account can only view or revoke sessions created by the device owner after explicit local consent.</p>}
        {remoteBrowserStatus && <p role="status" style={muted}>{remoteBrowserStatus}</p>}
        {!!remoteBrowserSessions.length && <div style={{ display: 'grid', gap: 6, marginTop: 8 }}>
          <b style={{ fontSize: 13 }}>Authorized browser sessions</b>
          {remoteBrowserSessions.map(session => <div key={session.session_id} style={{ display: 'flex', gap: 8, alignItems: 'center', padding: 8, border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 12 }}>
            <span style={{ flex: 1, overflowWrap: 'anywhere' }}>{session.session_id} · {session.revoked ? 'Revoked' : session.agent_connected ? 'Browser online' : 'Waiting for browser'}</span>
            <button type="button" style={{ ...action, padding: '5px 8px' }} disabled={session.revoked || !session.agent_connected || !!remoteBrowserSocket} onClick={() => viewRemoteBrowserSession(session.session_id)}>View user browser</button>
            <button type="button" style={{ ...action, padding: '5px 8px', background: '#475569' }} onClick={() => loadRemoteBrowserAudit(session.session_id)}>Activity</button>
            {!session.revoked && <button type="button" style={{ ...action, padding: '5px 8px', background: '#b91c1c' }} onClick={() => revokeListedBrowserSession(session.session_id)}>Revoke</button>}
          </div>)}
        </div>}
        {!!remoteBrowserAudit.length && <div style={{ marginTop: 8, padding: 8, border: '1px solid #e2e8f0', borderRadius: 7, maxHeight: 180, overflow: 'auto' }}>
          <b style={{ fontSize: 13 }}>Recent session activity (metadata only)</b>
          {remoteBrowserAudit.map(event => <div key={event.id} style={{ fontSize: 11, padding: '5px 0', borderTop: '1px solid #f1f5f9' }}>{event.at} · {event.actor} · {event.direction} · {event.type}</div>)}
        </div>}
        {browserEnabled && <p role="status" style={{ color: '#166534', fontSize: 13 }}>Extension connected with local user consent.</p>}
        {browserRuntime && <p style={muted}>Browser runtime: {browserRuntime}</p>}
        {browserError && <p role="alert" style={{ color: '#991b1b', fontSize: 13 }}>{browserError}</p>}
        {browserScreen && <img src={browserScreen} alt="User-consented active browser tab" style={{ display: 'block', width: '100%', maxHeight: 420, objectFit: 'contain', marginTop: 10, background: '#0f172a', borderRadius: 8 }}/>}
        {!!browserTabs.length && <div style={{ marginTop: 10, display: 'grid', gap: 5 }}>
          <b style={{ fontSize: 13 }}>Open tabs visible to this browser profile</b>
          {browserTabs.map(tab => <div key={tab.id} style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 12, padding: 7, border: '1px solid #e2e8f0', borderRadius: 6, overflowWrap: 'anywhere' }}><div style={{ flex: 1, minWidth: 0 }}><b>{tab.active ? 'Active · ' : ''}{tab.title}</b><div style={muted}>{tab.url}</div></div>{!tab.active && <button type="button" style={{ ...action, padding: '5px 8px' }} onClick={() => sendBrowserAction('tab.activate', { tabId: tab.id })}>Activate</button>}</div>)}
        </div>}
        {(canControlLocalBrowser || remoteBrowserSocket?.readyState === WebSocket.OPEN) && <>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 8, marginTop: 12 }}>
          <label style={{ display: 'grid', gap: 5, fontSize: 12 }}>Active-tab CSS selector<input value={browserSelector} onChange={e => setBrowserSelector(e.target.value)} placeholder="#search, input[name=q]" style={{ padding: 8, border: '1px solid #cbd5e1', borderRadius: 6 }}/></label>
          <label style={{ display: 'grid', gap: 5, fontSize: 12 }}>Text to enter<input value={browserValue} onChange={e => setBrowserValue(e.target.value)} maxLength={4000} style={{ padding: 8, border: '1px solid #cbd5e1', borderRadius: 6 }}/></label>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
          <button type="button" style={action} disabled={!browserSelector.trim()} onClick={() => sendBrowserAction('tab.click', { selector: browserSelector })}>Click element</button>
          <button type="button" style={action} disabled={!browserSelector.trim()} onClick={() => sendBrowserAction('tab.type', { selector: browserSelector, value: browserValue })}>Type text</button>
        </div>
        <label style={{ display: 'grid', gap: 5, fontSize: 12, marginTop: 10 }}>Navigate active tab (HTTP / HTTPS only)<input value={browserUrl} onChange={e => setBrowserUrl(e.target.value)} placeholder="https://example.com" style={{ padding: 8, border: '1px solid #cbd5e1', borderRadius: 6 }}/></label>
        <button type="button" style={{ ...action, marginTop: 8 }} disabled={!browserUrl.trim()} onClick={() => sendBrowserAction('tab.navigate', { url: browserUrl })}>Navigate active tab</button>
        </>}
      </div>}

      {capabilities.screen_view && <button type="button" style={{ ...action, marginTop: 8, background: '#0369a1' }} onClick={() => onConnect(device)}><Monitor size={15}/> Open live screen</button>}
      <div style={{ marginTop: 16 }}>
        <h4 style={{ margin: '0 0 8px', display: 'flex', alignItems: 'center', gap: 7 }}><Activity size={16}/> Approved device operations</h4>
        {capabilities.diagnostics && workspace.available_operations?.length ? <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {workspace.available_operations.map(operation => <button key={operation} type="button" style={{ ...action, background: '#334155' }} disabled={!!busy} onClick={() => run(operation)}><Play size={13}/>{OPERATION_LABELS[operation] || operation}</button>)}
        </div> : <p style={muted}>No remote diagnostic job can run until this device has an enrolled, online executor.</p>}
        {busy && <p role="status" style={muted}>{jobStatus || 'Working…'}</p>}
        {result && <pre style={{ marginTop: 12, padding: 12, borderRadius: 8, background: '#0f172a', color: '#e2e8f0', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', maxHeight: 360, overflow: 'auto', fontSize: 12 }}>{JSON.stringify(result, null, 2)}</pre>}
      </div>
      <div style={{ borderTop: '1px solid #e2e8f0', marginTop: 16, paddingTop: 12, display: 'flex', gap: 8, alignItems: 'center', ...muted }}>
        <ShieldCheck size={15}/> Session is authenticated and owner-scoped. Terminal and file operations remain disabled until dedicated adapters and approval controls are implemented.
      </div>
    </>}
  </section>
}
