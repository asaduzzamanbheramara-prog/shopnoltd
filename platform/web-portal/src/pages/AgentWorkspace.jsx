import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, Bot, Check, FileText, Globe, MonitorPlay, RefreshCw, Send, ShieldCheck, Sparkles, X } from 'lucide-react'
import { tryRefresh } from '../lib/tokenRefresh'

// Agent mode: talks to agent-service (/ws/ui). Auth is the same Keycloak access token the
// rest of the portal already keeps in localStorage ('shopno_token'); nothing new is stored.
const AGENT_WS_URL = 'wss://agent.shopnoltd.dpdns.org/ws/ui'
const STATUS_LABEL = {
  connecting: 'Connecting…',
  connected: 'Connected',
  disconnected: 'Disconnected · reconnecting…',
  auth_failed: 'Please sign in again',
  forbidden: 'This page is not allowed to use the agent'
}

function tokenExpiresInMs(token) {
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
    return payload.exp * 1000 - Date.now()
  } catch { return 0 }
}

async function freshToken() {
  let token = localStorage.getItem('shopno_token')
  if (!token || tokenExpiresInMs(token) < 60000) {
    token = (await tryRefresh()) || localStorage.getItem('shopno_token')
  }
  return token && tokenExpiresInMs(token) > 0 ? token : null
}

function browserConfigStorageKey() {
  try {
    const token = localStorage.getItem('shopno_token')
    const encoded = token?.split('.')[1]
    if (!encoded) return null
    const payload = JSON.parse(atob(encoded.replace(/-/g, '+').replace(/_/g, '/')))
    const subject = String(payload.sub || '').trim()
    return subject ? `shopno_agent_browser_config:${encodeURIComponent(subject)}` : null
  } catch { return null }
}

function readSavedBrowserConfig() {
  const key = browserConfigStorageKey()
  if (!key) return null
  try {
    const value = JSON.parse(localStorage.getItem(key) || 'null')
    return value && typeof value === 'object' && !Array.isArray(value) ? value : null
  } catch { return null }
}

function describeApproval(tool, args) {
  if (!args) return tool
  if (args.action === 'open') return `Open this page in your browser:\n${args.url}`
  if (args.action === 'click') return `Click this element:\n${args.selector}`
  if (args.action === 'type') return `Type into: ${args.selector}\n\n“${String(args.text || '').slice(0, 300)}”`
  return JSON.stringify(args, null, 2).slice(0, 600)
}

const card = { border: '1px solid #e5e7eb', borderRadius: 12, padding: '10px 12px', background: '#fff', fontSize: 14 }
const smallBtn = { border: '1px solid #d1d5db', background: '#fff', borderRadius: 8, padding: '6px 12px', cursor: 'pointer', fontWeight: 600, fontSize: 13 }

function PlanCard({ plan }) {
  if (!plan.length) return null
  const done = plan.filter((step) => step.status === 'done').length
  return (
    <div style={{ ...card, background: '#f9fafb' }}>
      <div style={{ fontWeight: 700, marginBottom: 6 }}>Plan · {done}/{plan.length} done</div>
      {plan.map((step, index) => (
        <div key={index} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', padding: '3px 0', color: step.status === 'done' ? '#6b7280' : '#111827' }}>
          <span style={{ width: 18, flex: '0 0 18px', textAlign: 'center' }}>{step.status === 'done' ? <Check size={14} color="#10a37f" /> : step.status === 'doing' ? '▶' : '○'}</span>
          <span className="shopno-agent-plan-title" style={{ textDecoration: step.status === 'done' ? 'line-through' : 'none', fontWeight: step.status === 'doing' ? 700 : 400 }}>{step.title}</span>
        </div>
      ))}
    </div>
  )
}

function ToolCard({ item }) {
  const [open, setOpen] = useState(false)
  const summary = item.args?.action ? `${item.name} · ${item.args.action}` : item.name
  const target = item.args?.url || item.args?.selector || item.args?.path || item.args?.command || ''
  return (
    <div style={{ ...card, background: '#f9fafb' }}>
      <button type="button" onClick={() => setOpen((value) => !value)} style={{ border: 0, background: 'transparent', padding: 0, cursor: 'pointer', textAlign: 'left', width: '100%', display: 'flex', gap: 8, alignItems: 'center', font: 'inherit' }}>
        <span style={{ fontWeight: 700, minWidth: 0, overflowWrap: 'anywhere' }}>{summary}</span>
        <span className="shopno-agent-tool-target" style={{ color: '#6b7280', flex: 1 }}>{String(target).slice(0, 120)}</span>
        <span style={{ color: item.result === null ? '#b45309' : '#10a37f', fontSize: 12 }}>{item.result === null ? 'running…' : 'done'}</span>
      </button>
      {open && <pre style={{ margin: '8px 0 0', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', fontSize: 12, color: '#374151', maxHeight: 260, overflow: 'auto' }}>{JSON.stringify(item.args, null, 2)}{item.result !== null ? `\n\n→ ${item.result}` : ''}</pre>}
    </div>
  )
}

function ApprovalCard({ item, onRespond }) {
  const pending = item.state === 'pending'
  return (
    <div style={{ ...card, border: '2px solid #f59e0b', background: '#fffbeb' }} role="alertdialog" aria-label="Approval needed">
      <div style={{ fontWeight: 700, marginBottom: 6 }}>The agent wants your approval</div>
      <pre style={{ margin: '0 0 10px', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', font: 'inherit', fontSize: 13 }}>{describeApproval(item.tool, item.args)}</pre>
      {pending ? (
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <button type="button" onClick={() => onRespond(item, true)} style={{ ...smallBtn, background: '#10a37f', color: '#fff', borderColor: '#10a37f' }}>Allow once</button>
          <button type="button" onClick={() => onRespond(item, false)} style={smallBtn}>Deny</button>
          <span style={{ fontSize: 12, color: '#92400e' }}>Expires in 2 minutes</span>
        </div>
      ) : <div style={{ fontSize: 13, color: '#6b7280' }}>{item.state === 'allowed' ? 'Allowed' : item.state === 'denied' ? 'Denied' : 'Expired'}</div>}
    </div>
  )
}

export default function AgentWorkspace() {
  const [status, setStatus] = useState('connecting')
  const [model, setModel] = useState('auto')
  const [modelCatalog, setModelCatalog] = useState([])
  const [browserCatalog, setBrowserCatalog] = useState(null)
  const [browserConfig, setBrowserConfig] = useState(null)
  const [browserConfigStatus, setBrowserConfigStatus] = useState('')
  const [browserPreview, setBrowserPreview] = useState(null)
  const [goal, setGoal] = useState('')
  const [running, setRunning] = useState(false)
  const [plan, setPlan] = useState([])
  const [items, setItems] = useState([])
  const wsRef = useRef(null)
  const genRef = useRef(0)
  const aliveRef = useRef(false)
  const retryRef = useRef(0)
  const timerRef = useRef(null)
  const idRef = useRef(0)
  const scrollRef = useRef(null)

  const push = useCallback((entry) => setItems((current) => [...current, { id: ++idRef.current, ...entry }]), [])

  const handle = useCallback((m) => {
    switch (m.type) {
      case 'user': push({ kind: 'user', text: String(m.text || '') }); break
      case 'state':
        setRunning(m.running === true)
        setItems((cur) => cur.map((it, i) => (it.kind === 'approval' && it.state === 'pending' && !(m.running === true && i === cur.length - 1) ? { ...it, state: 'expired' } : it)))
        break
      case 'auth_ok': setStatus('connected'); retryRef.current = 0; break
      case 'models': setModelCatalog(Array.isArray(m.items) ? m.items : []); break
      case 'browser_catalog': {
        setBrowserCatalog(m.catalog || null)
        const saved = readSavedBrowserConfig()
        setBrowserConfig(saved || m.config || null)
        if (saved && wsRef.current?.readyState === 1) {
          setBrowserConfigStatus('Restoring settings saved in this browser…')
          wsRef.current.send(JSON.stringify({ type: 'browser_config', config: saved }))
        }
        break
      }
      case 'browser_config_saved': {
        setBrowserConfig(m.config || null)
        const key = browserConfigStorageKey()
        if (key && m.config) {
          try { localStorage.setItem(key, JSON.stringify(m.config)) } catch {}
        }
        setBrowserConfigStatus('Saved on this browser for this signed-in account')
        break
      }
      case 'browser_config_error':
        if (m.config) setBrowserConfig(m.config)
        setBrowserConfigStatus(String(m.text || 'Configuration rejected'))
        break
      case 'model': push({ kind: 'text', text: `Using model: ${String(m.display_name || m.model || '')}` }); break
      case 'model_failover': push({ kind: 'error', text: `Model ${String(m.display_name || m.model || '')} is temporarily unavailable. ${String(m.reason || 'Switching to another eligible model.')}` }); break
      case 'text': push({ kind: 'text', text: String(m.text || '') }); break
      case 'plan': setPlan(Array.isArray(m.steps) ? m.steps.slice(0, 20) : []); break
      case 'tool':
        if (m.name !== 'update_plan') push({ kind: 'tool', name: m.name, args: m.args, result: null })
        break
      case 'result':
        setItems((current) => {
          for (let i = current.length - 1; i >= 0; i -= 1) {
            const it = current[i]
            if (it.kind === 'tool' && it.name === m.name && it.result === null) {
              const copy = [...current]
              copy[i] = { ...it, result: String(m.result ?? '') }
              return copy
            }
          }
          return current
        })
        break
      case 'file': push({ kind: 'file', path: String(m.path || '') }); break
      case 'screenshot':
        if (typeof m.image === 'string' && m.image.startsWith('data:image/jpeg;base64,')) setBrowserPreview({ image: m.image, url: String(m.url || ''), title: String(m.title || ''), capturedAt: Number(m.captured_at || Date.now() / 1000) })
        break
      case 'approval': push({ kind: 'approval', approvalId: m.id, tool: m.tool, args: m.args, state: 'pending' }); break
      case 'error': push({ kind: 'error', text: String(m.text || 'Something went wrong.') }); break
      case 'done': setRunning(false); break
      default: break
    }
  }, [push])

  const connect = useCallback(async () => {
    if (!aliveRef.current) return
    const gen = ++genRef.current
    setStatus('connecting')
    const token = await freshToken()
    if (gen !== genRef.current) return
    if (!token) { setStatus('auth_failed'); return }
    const ws = new WebSocket(AGENT_WS_URL)
    wsRef.current = ws
    ws.onopen = () => { setItems([]); setPlan([]); ws.send(JSON.stringify({ type: 'auth', token })) }
    ws.onmessage = (event) => {
      let message
      try { message = JSON.parse(event.data) } catch { return }
      if (message && typeof message === 'object') handle(message)
    }
    ws.onclose = (event) => {
      if (gen !== genRef.current) return
      wsRef.current = null
      setRunning(false)
      setItems((current) => current.map((it) => (it.kind === 'approval' && it.state === 'pending' ? { ...it, state: 'expired' } : it)))
      if (!aliveRef.current) return
      if (event.code === 4403) { setStatus('forbidden'); return }
      setStatus('disconnected')
      const delay = Math.min(30000, 1000 * 2 ** retryRef.current)
      retryRef.current += 1
      timerRef.current = setTimeout(connect, delay)
    }
    ws.onerror = () => {}
  }, [handle])

  useEffect(() => {
    aliveRef.current = true
    connect()
    return () => {
      aliveRef.current = false
      genRef.current += 1
      clearTimeout(timerRef.current)
      wsRef.current?.close()
      wsRef.current = null
    }
  }, [connect])

  // Keep the socket warm (Cloudflare drops idle sockets) and extend the server-side session.
  useEffect(() => {
    const ping = setInterval(() => {
      const ws = wsRef.current
      if (ws?.readyState === 1) ws.send(JSON.stringify({ ping: 1 }))
    }, 25000)
    const refresh = setInterval(async () => {
      const ws = wsRef.current
      if (ws?.readyState !== 1) return
      const token = await freshToken()
      if (token && ws.readyState === 1) ws.send(JSON.stringify({ type: 'auth', token }))
    }, 4 * 60 * 1000)
    return () => { clearInterval(ping); clearInterval(refresh) }
  }, [])

  useEffect(() => {
    const element = scrollRef.current
    if (element) element.scrollTo({ top: element.scrollHeight, behavior: 'smooth' })
  }, [items.length, plan])

  function respond(item, approved) {
    const ws = wsRef.current
    if (ws?.readyState !== 1) return
    ws.send(JSON.stringify({ type: 'approval', id: item.approvalId, approved }))
    setItems((current) => current.map((it) => (it.id === item.id ? { ...it, state: approved ? 'allowed' : 'denied' } : it)))
  }

  function updateBrowserConfig(key, value) {
    const ws = wsRef.current
    if (!browserConfig || ws?.readyState !== 1 || running) return
    const next = { ...browserConfig, [key]: value }
    if (key === 'country' && browserConfig.mode === 'auto') {
      const country = browserCatalog?.countries?.find((item) => item.code === value)
      if (value === 'US') next.timezone = 'America/New_York'
      else if (country?.default_timezone) next.timezone = country.default_timezone
      const preferred = value === 'BD' ? 'bn_BD' : `en_${value}`
      if (browserCatalog?.locales?.includes(preferred)) next.locale = preferred
      else if (!browserCatalog?.locales?.includes(next.locale)) next.locale = 'en'
    }
    setBrowserConfig(next)
    setBrowserConfigStatus('Saving…')
    ws.send(JSON.stringify({ type: 'browser_config', config: next }))
  }

  function cancel() {
    const ws = wsRef.current
    if (ws?.readyState === 1) ws.send(JSON.stringify({ type: 'cancel' }))
  }

  function send() {
    const text = goal.trim()
    const ws = wsRef.current
    if (!text || running || status !== 'connected' || ws?.readyState !== 1) return
    setPlan([])
    setRunning(true)
    ws.send(JSON.stringify({ goal: text, model }))
    setGoal('')
  }

  const connected = status === 'connected'
  const modelUnavailable = items.some((item) => item.kind === 'error' && /No healthy free model/i.test(item.text))
  const activityItems = items.filter((item) => item.kind === 'tool' || item.kind === 'file')

  return (
    <div className="shopno-agent-shell">
      <style>{`
        .shopno-agent-shell{display:flex;flex:1;min-height:0;min-width:0;flex-direction:column;background:#f7f8fa;color:#111827}
        .shopno-agent-topbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 20px;background:#fff;border-bottom:1px solid #e5e7eb}
        .shopno-agent-brand{display:flex;align-items:center;gap:9px;font-weight:750;letter-spacing:-.02em;margin-right:auto}
        .shopno-agent-brandmark{display:grid;place-items:center;width:32px;height:32px;border-radius:10px;background:#111827;color:#fff}
        .shopno-agent-status{display:inline-flex;align-items:center;gap:7px;border:1px solid #e5e7eb;border-radius:999px;padding:5px 10px;font-size:12px;color:#4b5563;background:#fff}
        .shopno-agent-layout{display:grid;grid-template-columns:minmax(0,1.08fr) minmax(300px,.92fr);gap:14px;flex:1;min-height:0;padding:14px}
        .shopno-agent-main,.shopno-agent-side{display:flex;min-width:0;min-height:0;flex-direction:column;background:#fff;border:1px solid #e5e7eb;border-radius:16px;overflow:hidden}
        .shopno-agent-panelhead{display:flex;align-items:center;gap:8px;padding:12px 15px;border-bottom:1px solid #eef0f2;font-size:13px;font-weight:700}
        .shopno-agent-chat{flex:1;min-height:180px;overflow:auto;overscroll-behavior:contain;padding:18px}
        .shopno-agent-chatbody{display:flex;flex-direction:column;gap:12px;max-width:850px;margin:0 auto}
        .shopno-agent-welcome{padding:30px 18px;text-align:center;color:#6b7280}
        .shopno-agent-welcome h2{margin:12px 0 7px;color:#111827;font-size:22px;letter-spacing:-.03em}
        .shopno-agent-composer{padding:12px 16px 14px;border-top:1px solid #eef0f2;background:#fff}
        .shopno-agent-composer form{position:relative;border:1px solid #d1d5db;border-radius:15px;background:#fff;box-shadow:0 3px 12px rgba(15,23,42,.05)}
        .shopno-agent-composer textarea{display:block;width:100%;box-sizing:border-box;resize:vertical;min-height:68px;max-height:180px;border:0;outline:0;border-radius:15px;padding:13px 58px 13px 14px;font:inherit;line-height:1.5}
        .shopno-agent-send{position:absolute;right:9px;bottom:9px;width:36px;height:36px;border:0;border-radius:10px;display:grid;place-items:center;background:#111827;color:#fff;cursor:pointer}
        .shopno-agent-send:disabled{background:#d1d5db;cursor:not-allowed}
        .shopno-agent-sidebody{display:flex;flex:1;min-height:0;flex-direction:column;gap:12px;padding:13px;overflow:auto}
        .shopno-agent-preview{display:flex;flex:1;min-height:210px;align-items:center;justify-content:center;overflow:hidden;border:1px solid #e5e7eb;border-radius:12px;background:linear-gradient(135deg,#f8fafc,#eef2f7)}
        .shopno-agent-preview img{display:block;width:100%;height:100%;max-height:520px;object-fit:contain;background:#fff}
        .shopno-agent-empty{max-width:260px;padding:22px;text-align:center;color:#6b7280;font-size:13px;line-height:1.55}
        .shopno-agent-side-section{display:flex;flex-direction:column;gap:8px}
        .shopno-agent-side-title{display:flex;align-items:center;gap:7px;font-size:12px;font-weight:750;color:#4b5563;text-transform:uppercase;letter-spacing:.06em}
        .shopno-agent-activity{display:flex;flex-direction:column;gap:7px}
        .shopno-agent-model-error{display:flex;gap:9px;align-items:flex-start;padding:11px 14px;margin:12px 14px 0;border:1px solid #fecaca;border-radius:12px;background:#fff5f5;color:#991b1b;font-size:13px;line-height:1.45}
        .shopno-agent-model-label{display:flex;align-items:center;gap:7px;min-width:0;font-size:12px;color:#6b7280}
        .shopno-agent-model-select{max-width:min(52vw,270px);min-width:0;padding:7px 10px;border:1px solid #d1d5db;border-radius:9px;background:#fff;color:#111827;font-weight:650}
        .shopno-agent-tool-target{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .shopno-agent-plan-title{min-width:0;overflow-wrap:anywhere}
        @media(max-width:760px){.shopno-agent-topbar{padding:10px 12px}.shopno-agent-layout{grid-template-columns:minmax(0,1fr);padding:9px;gap:9px}.shopno-agent-main{min-height:420px}.shopno-agent-side{min-height:320px}.shopno-agent-preview{min-height:190px}.shopno-agent-chat{padding:13px}.shopno-agent-model-select{max-width:48vw}}
      `}</style>
      <header className="shopno-agent-topbar">
        <div className="shopno-agent-brand"><span className="shopno-agent-brandmark"><Bot size={18} /></span><span>Shopnoltd Agent</span></div>
        <span className="shopno-agent-status"><span style={{width:7,height:7,borderRadius:99,background:connected?'#10a37f':status==='connecting'?'#f59e0b':'#ef4444'}} />{STATUS_LABEL[status] || status}</span>
        <label className="shopno-agent-model-label">Model
          <select className="shopno-agent-model-select" value={model} onChange={(event)=>setModel(event.target.value)} disabled={running} aria-label="Agent model">
            <option value="auto">Auto · free models first</option>
            {modelCatalog.map((item)=><option key={item.model_key} value={item.model_key}>{item.free_tier?'Free · ':'Manual · '}{item.display_name}{item.provider_name?' · '+item.provider_name:''}</option>)}
          </select>
        </label>
        {(status==='disconnected'||status==='auth_failed')&&<button type="button" onClick={()=>{retryRef.current=0;clearTimeout(timerRef.current);connect()}} style={{...smallBtn,display:'inline-flex',alignItems:'center',gap:5}}><RefreshCw size={13}/> Reconnect</button>}
      </header>
      {modelUnavailable&&<div className="shopno-agent-model-error" role="alert"><X size={16} style={{flex:'0 0 auto',marginTop:1}}/><div><b>No healthy free model is available.</b><div>Agent tasks cannot start until an eligible free-tier model becomes healthy. Your existing account and provider settings have not been changed.</div></div></div>}
            {browserCatalog && browserConfig && (
        <details style={{ borderBottom: '1px solid #e5e7eb', padding: '8px 18px' }}>
          <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: 13 }}>Browser settings · {browserConfig.country} · {browserConfig.currency || 'USD'} · {browserConfig.locale.replace('_', '-')} · {browserConfig.timezone}</summary>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 9, padding: '12px 0 4px' }}>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Mode
              <select value={browserConfig.mode} onChange={(e) => updateBrowserConfig('mode', e.target.value)} style={smallBtn}>
                <option value="auto">Auto</option><option value="manual">Manual</option>
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Country
              <select value={browserConfig.country} onChange={(e) => updateBrowserConfig('country', e.target.value)} style={smallBtn}>
                {browserCatalog.countries.map((item) => <option key={item.code} value={item.code}>{item.name} ({item.code})</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Language
              <select value={browserConfig.locale.split('_')[0]} onChange={(e) => {
                const language = e.target.value
                const preferred = `${language}_${browserConfig.country}`
                updateBrowserConfig('locale', browserCatalog.locales.includes(preferred) ? preferred : language)
              }} style={smallBtn}>
                {browserCatalog.languages.map((item) => <option key={item.code} value={item.code}>{item.name} ({item.code})</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Default currency
              <select value={browserConfig.currency || 'USD'} onChange={(e) => updateBrowserConfig('currency', e.target.value)} style={smallBtn}>
                {(browserCatalog.currencies || ['USD', 'BDT']).map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Locale
              <select value={browserConfig.locale} onChange={(e) => updateBrowserConfig('locale', e.target.value)} style={smallBtn}>
                {browserCatalog.locales.map((item) => <option key={item} value={item}>{item.replace('_', '-')}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Timezone
              <select value={browserConfig.timezone} onChange={(e) => updateBrowserConfig('timezone', e.target.value)} style={smallBtn}>
                {(browserCatalog.timezones || ['UTC']).map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Browser GPS simulation
              <select value={browserConfig.geolocation_enabled ? 'enabled' : 'disabled'} onChange={(e) => updateBrowserConfig('geolocation_enabled', e.target.value === 'enabled')} style={smallBtn}>
                <option value="enabled">Enabled · browser location only</option><option value="disabled">Disabled</option>
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Latitude
              <input type="number" min="-90" max="90" step="0.000001" value={browserConfig.latitude} onChange={(e) => updateBrowserConfig('latitude', Number(e.target.value))} style={smallBtn} disabled={!browserConfig.geolocation_enabled} />
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Longitude
              <input type="number" min="-180" max="180" step="0.000001" value={browserConfig.longitude} onChange={(e) => updateBrowserConfig('longitude', Number(e.target.value))} style={smallBtn} disabled={!browserConfig.geolocation_enabled} />
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>IP route
              <select value={browserConfig.ip_route} onChange={(e) => updateBrowserConfig('ip_route', e.target.value)} style={smallBtn}>
                {browserCatalog.ip_routes.map((item) => <option key={item.id} value={item.id} disabled={!item.available}>{item.label}{item.available ? '' : ' · not configured'}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Device / worker
              <select value="shopnoltd-pc-1" disabled style={smallBtn}>
                {browserCatalog.device_targets.map((item) => <option key={item.id} value={item.id}>{item.label}{item.available ? '' : ' · offline / unregistered'}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Operating system
              <select value={browserConfig.operating_system} onChange={(e) => updateBrowserConfig('operating_system', e.target.value)} style={smallBtn}>
                {browserCatalog.operating_systems.map((item) => <option key={item.id} value={item.id} disabled={!item.available}>{item.id}{item.available ? '' : ' · unavailable'}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Browser engine
              <select value={browserConfig.browser_engine} onChange={(e) => updateBrowserConfig('browser_engine', e.target.value)} style={smallBtn}>
                {browserCatalog.browser_engines.map((item) => <option key={item.id} value={item.id} disabled={!item.available}>{item.id}{item.available ? '' : ' · not installed'}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Platform
              <select value={browserConfig.platform} onChange={(e) => updateBrowserConfig('platform', e.target.value)} style={smallBtn}>
                {browserCatalog.platforms.map((item) => <option key={item.id} value={item.id} disabled={!item.available}>{item.id}{item.available ? '' : ' · no verified device'}</option>)}
              </select>
            </label>
            <label style={{ display: 'grid', gap: 4, fontSize: 12, color: '#4b5563' }}>Browser profile
              <select value={browserConfig.profile} onChange={(e) => updateBrowserConfig('profile', e.target.value)} style={smallBtn}>
                {browserCatalog.profiles.map((item) => <option key={item.id} value={item.id} disabled={!item.available}>{item.label}{item.persistent ? ' · persistent' : ' · temporary'}</option>)}
              </select>
            </label>
          </div>
          <div style={{ fontSize: 12, color: '#6b7280', paddingTop: 6 }}>{browserConfigStatus || 'Settings are saved in this browser for this signed-in account and restored to Agent Service when it connects; they do not sync across browsers/devices. Browser GPS affects only navigator.geolocation, not public IP, physical location, billing or shipping address. Address forms require approved browser actions.'}</div>
        </details>
      )}
      <div className="shopno-agent-layout">
        <section className="shopno-agent-main">
          <div className="shopno-agent-panelhead"><Sparkles size={16}/> Agent conversation <span style={{marginLeft:'auto',color:'#9ca3af',fontWeight:500}}>Task workspace</span></div>
          <div ref={scrollRef} className="shopno-agent-chat"><div className="shopno-agent-chatbody">
            {!items.length&&<div className="shopno-agent-welcome"><div style={{width:54,height:54,margin:'0 auto',borderRadius:16,display:'grid',placeItems:'center',background:'#111827',color:'#fff'}}><Bot size={27}/></div><h2>What should Shopnoltd do?</h2><p style={{margin:0}}>Describe the outcome. The agent will prepare a plan, show its progress and request approval before browser actions.</p><div style={{display:'flex',justifyContent:'center',flexWrap:'wrap',gap:7,marginTop:16}}><span className="shopno-agent-status"><ShieldCheck size={13}/> Approval before actions</span><span className="shopno-agent-status"><Globe size={13}/> Isolated browser</span></div></div>}
            {items.map((item)=>{
              if(item.kind==='shot'||item.kind==='tool'||item.kind==='file')return null
              if(item.kind==='user')return <div key={item.id} style={{alignSelf:'flex-end',maxWidth:'88%',background:'#111827',color:'#fff',borderRadius:14,padding:'10px 14px',whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{item.text}</div>
              if(item.kind==='text')return <div key={item.id} style={{lineHeight:1.65,whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{item.text}</div>
              if(item.kind==='approval')return <ApprovalCard key={item.id} item={item} onRespond={respond}/>
              if(item.kind==='error')return <div key={item.id} role="alert" style={{...card,background:'#fff5f5',color:'#991b1b',borderColor:'#fecaca',display:'flex',gap:8}}><X size={15} style={{flex:'0 0 auto',marginTop:2}}/>{item.text}</div>
              return null
            })}
            {running&&<div style={{display:'flex',alignItems:'center',gap:8,color:'#6b7280',fontSize:13}}><Activity size={15}/> Working on your task… <button type="button" onClick={cancel} style={{...smallBtn,marginLeft:'auto'}}>Stop</button></div>}
          </div></div>
          <div className="shopno-agent-composer"><form onSubmit={(event)=>{event.preventDefault();send()}}>
            <textarea value={goal} onChange={(event)=>setGoal(event.target.value)} onKeyDown={(event)=>{if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();send()}}} rows={2} maxLength={4000} placeholder={connected?'Describe the task for your agent…':'Waiting for agent connection…'} disabled={!connected||running}/>
            <button className="shopno-agent-send" type="submit" disabled={!connected||running||!goal.trim()} aria-label="Send goal" title="Send"><Send size={17}/></button>
          </form><div style={{textAlign:'center',fontSize:11,color:'#9ca3af',marginTop:8}}>Enter to send · The agent asks before opening pages, clicking or typing</div></div>
        </section>
        <aside className="shopno-agent-side">
          <div className="shopno-agent-panelhead"><MonitorPlay size={16}/> Browser workspace <span style={{marginLeft:'auto',fontSize:11,color:connected?'#059669':'#9ca3af',fontWeight:600}}>{connected?'SESSION READY':'OFFLINE'}</span></div>
          <div className="shopno-agent-sidebody">
            <div className="shopno-agent-preview">{browserPreview?<div style={{width:'100%',height:'100%',display:'flex',flexDirection:'column'}}><img src={browserPreview.image} alt="Live isolated browser preview"/><div style={{display:'flex',gap:8,alignItems:'center',padding:'7px 9px',borderTop:'1px solid #e5e7eb',fontSize:11,color:'#64748b',background:'#fff'}}><span style={{width:7,height:7,borderRadius:99,background:'#10a37f'}}/> LIVE PREVIEW <span style={{overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap',flex:1}}>{browserPreview.title || browserPreview.url || 'Isolated Chromium'}</span><span>{new Date(browserPreview.capturedAt*1000).toLocaleTimeString()}</span></div></div>:<div className="shopno-agent-empty"><Globe size={30} style={{marginBottom:10,color:'#94a3b8'}}/><div style={{color:'#334155',fontWeight:700,marginBottom:5}}>Browser preview</div>The isolated Chromium session will appear here after an approved browser action. No page has been opened by this layout.</div>}</div>
            <div className="shopno-agent-side-section"><div className="shopno-agent-side-title"><Check size={14}/> Execution plan</div>{plan.length?<PlanCard plan={plan}/>:<div style={{...card,color:'#9ca3af',fontSize:13}}>Your task plan will appear here when the agent starts.</div>}</div>
            <div className="shopno-agent-side-section"><div className="shopno-agent-side-title"><Activity size={14}/> Activity</div><div className="shopno-agent-activity">{activityItems.length?activityItems.slice(-8).map((item)=>item.kind==='tool'?<ToolCard key={item.id} item={item}/>:<div key={item.id} style={{...card,display:'flex',alignItems:'center',gap:8}}><FileText size={15}/><span>File saved: <b>{item.path}</b></span></div>):<div style={{...card,color:'#9ca3af',fontSize:13}}>Agent actions and results will be listed here.</div>}</div></div>
          </div>
        </aside>
      </div>
    </div>
  )
}