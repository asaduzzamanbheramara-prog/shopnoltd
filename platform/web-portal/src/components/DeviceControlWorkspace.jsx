import { useEffect, useState } from 'react'
import { Activity, Monitor, Terminal, Folder, ShieldCheck, RefreshCw, X, Play, AlertCircle } from 'lucide-react'

const panel = { marginTop: 16, padding: 16, border: '1px solid #cbd5e1', borderRadius: 12, background: '#f8fafc' }
const action = { display: 'inline-flex', alignItems: 'center', gap: 7, border: 0, borderRadius: 8, padding: '8px 11px', background: '#0f172a', color: '#fff', cursor: 'pointer', fontWeight: 600 }
const muted = { color: '#64748b', fontSize: 13 }

const OPERATION_LABELS = {
  'system.info': 'System profile',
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

export default function DeviceControlWorkspace({ device, request, onClose, onConnect }) {
  const [workspace, setWorkspace] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [jobStatus, setJobStatus] = useState('')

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
          ['Browser tab control', capabilities.browser_tabs],
        ].map(([label, enabled]) => <div key={label} style={{ padding: 10, borderRadius: 8, background: '#fff', border: '1px solid #e2e8f0', fontSize: 12 }}>
          <b style={{ color: enabled ? '#166534' : '#64748b' }}>{enabled ? 'Available' : 'Not available'}</b>
          <div>{label}</div>
        </div>)}
      </div>
      {capabilities.reason && <p style={{ ...muted, marginTop: 12 }}>{capabilities.reason}</p>}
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
