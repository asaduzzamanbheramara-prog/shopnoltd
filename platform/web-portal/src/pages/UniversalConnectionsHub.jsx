import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Cable, Monitor, Puzzle, Globe, Bot, ShieldCheck, ExternalLink } from 'lucide-react'
import Devices from './Devices'
import AIConnections from './AIConnections'
import OmnichannelConnections from './OmnichannelConnections'
import PlatformDirectory from './PlatformDirectory'
import { platformApi } from '../lib/platformApi'

const tabs = [
  { id: 'overview', label: 'Overview', icon: Cable },
  { id: 'extensions', label: 'Extensions & browsers', icon: Puzzle },
  { id: 'devices', label: 'Devices & operating systems', icon: Monitor },
  { id: 'platforms', label: 'Websites & platforms', icon: Globe },
  { id: 'ai', label: 'AI & API connections', icon: Bot },
]

const card = { border: '1px solid #e2e8f0', borderRadius: 14, padding: 18, background: '#fff' }
const action = { display: 'inline-flex', alignItems: 'center', gap: 7, border: '1px solid #cbd5e1', borderRadius: 8, padding: '9px 12px', background: '#fff', color: '#0f172a', textDecoration: 'none', fontWeight: 650 }

export default function UniversalConnectionsHub() {
  const [tab, setTab] = useState('overview')
  const [overview, setOverview] = useState(null)
  const [overviewError, setOverviewError] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const refreshOverview = async () => {
    setRefreshing(true)
    setOverviewError('')
    try { setOverview(await platformApi.connectionsOverview()) }
    catch (error) { setOverviewError(error.message || 'Could not load connection summary.') }
    finally { setRefreshing(false) }
  }
  useEffect(() => {
    let active = true
    platformApi.connectionsOverview()
      .then(data => { if (active) setOverview(data) })
      .catch(error => { if (active) setOverviewError(error.message || 'Could not load connection summary.') })
    return () => { active = false }
  }, [])
  return <main style={{ maxWidth: 1200, margin: '0 auto', padding: '26px 16px 80px', color: '#172033', fontFamily: 'system-ui,sans-serif' }}>
    <header style={{ marginBottom: 20 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 9, color: '#0369a1', fontWeight: 700, fontSize: 13 }}><Cable size={17}/> SHOPNOLTD UNIVERSAL CONNECTIONS</div>
      <h1 style={{ margin: '7px 0 5px', fontSize: 'clamp(25px,4vw,36px)' }}>Connections & Devices Hub</h1>
      <p style={{ margin: 0, color: '#64748b', lineHeight: 1.6 }}>One workspace for browser extensions, connected devices, external websites, OAuth accounts, APIs and AI services. Each connection remains scoped to your signed-in account and its permissions.</p>
    </header>
    <nav aria-label="Connection categories" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 20 }}>
      {tabs.map(item => { const Icon = item.icon; return <button key={item.id} type="button" onClick={() => setTab(item.id)} aria-pressed={tab === item.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 7, border: tab === item.id ? '1px solid #0369a1' : '1px solid #cbd5e1', borderRadius: 9, padding: '10px 12px', background: tab === item.id ? '#eff6ff' : '#fff', color: tab === item.id ? '#075985' : '#334155', cursor: 'pointer', fontWeight: 650 }}><Icon size={16}/>{item.label}</button> }) }
    </nav>

    {tab === 'overview' && <>
      <section style={{ ...card, marginBottom: 16, background: '#f8fafc' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 750 }}><ShieldCheck size={19}/> One identity, separated permissions</div>
        <p style={{ margin: '8px 0 0', color: '#475569', lineHeight: 1.6 }}>The Platform Owner / Super Admin manages platform policy and authorized administration. Internal staff and external customers use their own Shopnoltd accounts and workspaces, with connections isolated to each signed-in account. Shopnoltd AI runs as a separate service identity. ChatGPT is an external assistant/provider, not a fabricated Shopnoltd user.</p>
      </section>
      <section style={{ ...card, marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
          <h2 style={{ fontSize: 17, margin: 0 }}>Live account connection summary</h2>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span role="status" style={{ color: overview ? '#047857' : overviewError ? '#b45309' : '#64748b', fontSize: 12 }}>
              {overview ? (overview.health?.status === 'degraded' ? 'Partially loaded · some services unavailable' : 'Account-scoped data loaded') : overviewError ? 'Summary unavailable' : 'Loading account summary…'}
            </span>
            <button type="button" style={action} onClick={refreshOverview} disabled={refreshing}>{refreshing ? 'Refreshing…' : 'Refresh status'}</button>
          </div>
        </div>
        {overview ? <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))', gap: 10, marginTop: 13 }}>
          {[
            ['Providers', overview.summary?.provider_count ?? 0],
            ['Configured providers', overview.summary?.configured_provider_count ?? 0],
            ['Connected accounts', overview.summary?.connected_account_count ?? 0],
            ['Capabilities', overview.summary?.capability_count ?? 0],
          ].map(([label, value]) => <div key={label} style={{ border: '1px solid #e2e8f0', borderRadius: 10, padding: 12 }}>
            <div style={{ color: '#64748b', fontSize: 12 }}>{label}</div>
            <div style={{ fontSize: 25, fontWeight: 750, marginTop: 3 }}>{value}</div>
          </div>)}
        </div> : <p style={{ margin: '9px 0 0', color: '#64748b', fontSize: 13 }}>{overviewError || 'Reading this account’s provider and connection metadata.'}</p>}
        {overviewError && <p role="alert" style={{ margin: '10px 0 0', color: '#b45309', fontSize: 12 }}>{overviewError} Showing the last successfully loaded summary.</p>}
        {overview && <p style={{ margin: '10px 0 0', color: '#64748b', fontSize: 12, lineHeight: 1.5 }}>“Configured” means provider credentials/settings are present. It does not mean a live API health test has passed. Connected account counts are based on account records marked connected.</p>}
        {overview?.health?.status === 'degraded' && <div role="status" style={{ marginTop: 10, padding: 11, borderRadius: 9, background: '#fffbeb', color: '#92400e', fontSize: 13 }}>
          Some connection data sources are temporarily unavailable. Available sections are shown below; refresh to retry unavailable sections.
          {Object.entries(overview.health.components || {}).filter(([, status]) => status !== 'available').map(([name]) => <span key={name}> {name} unavailable.</span>)}
        </div>}
      </section>
      {overview && <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(260px,1fr))', gap: 12, marginBottom: 16 }}>
        <section style={card}>
          <h2 style={{ fontSize: 17, margin: '0 0 10px' }}>Provider readiness</h2>
          {overview.providers?.length ? <div style={{ display: 'grid', gap: 8 }}>{overview.providers.map((provider, index) => {
            const configured = provider?.configured === true
            const name = provider?.provider || provider?.name || provider?.id || `Provider ${index + 1}`
            return <div key={`${name}-${index}`} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, borderBottom: '1px solid #e2e8f0', paddingBottom: 8 }}>
              <span style={{ fontWeight: 650, textTransform: 'capitalize' }}>{String(name).replace(/[-_]/g, ' ')}</span>
              <span style={{ color: configured ? '#047857' : '#64748b', fontSize: 12, fontWeight: 700 }}>{configured ? 'Configured' : 'Not configured'}</span>
            </div>
          })}</div> : <p style={{ color: '#64748b', fontSize: 13 }}>No provider records were returned for this account.</p>}
        </section>
        <section style={card}>
          <h2 style={{ fontSize: 17, margin: '0 0 10px' }}>Connected accounts</h2>
          {overview.connections?.length ? <div style={{ display: 'grid', gap: 8 }}>{overview.connections.map((connection, index) => {
            const name = connection?.display_name || connection?.username || connection?.platform_account_id || connection?.platform || `Account ${index + 1}`
            const status = String(connection?.status || 'unknown').toLowerCase()
            const statusColor = status === 'connected' ? '#047857' : status === 'pending' ? '#b45309' : '#64748b'
            return <div key={connection?.id || `${name}-${index}`} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, borderBottom: '1px solid #e2e8f0', paddingBottom: 8 }}>
              <span style={{ fontWeight: 650, overflowWrap: 'anywhere' }}>{name}</span>
              <span style={{ color: statusColor, fontSize: 12, fontWeight: 700, textTransform: 'capitalize' }}>{status.replace(/[-_]/g, ' ')}</span>
            </div>
          })}</div> : <p style={{ color: '#64748b', fontSize: 13 }}>No external accounts are connected to this Shopnoltd account yet.</p>}
        </section>
      </div>}
      {overview && <section style={{ ...card, marginBottom: 16 }}>
        <h2 style={{ fontSize: 17, margin: '0 0 10px' }}>Available capabilities</h2>
        {overview.capabilities?.length ? <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7 }}>{overview.capabilities.map((capability, index) => {
          const label = [capability?.platform, capability?.action || capability?.capability || capability?.name].filter(Boolean).join(' · ') || `Capability ${index + 1}`
          return <span key={`${label}-${index}`} style={{ border: '1px solid #cbd5e1', borderRadius: 999, padding: '5px 9px', color: '#334155', fontSize: 12 }}>{label}</span>
        })}</div> : <p style={{ color: '#64748b', fontSize: 13 }}>No capability records were returned.</p>}
      </section>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(235px,1fr))', gap: 12 }}>
        <section style={card}><Puzzle size={22}/><h2 style={{ fontSize: 18, margin: '9px 0 5px' }}>Browser extensions</h2><p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.55 }}>Connect the Shopno Agent Browser extension for approved tab automation. Browser Profile presence pairing is a separate, limited integration.</p><button type="button" style={action} onClick={() => setTab('extensions')}>Manage browser</button></section>
        <section style={card}><Monitor size={22}/><h2 style={{ fontSize: 18, margin: '9px 0 5px' }}>Devices & OS</h2><p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.55 }}>Enroll Windows, Ubuntu/WSL2, Linux, macOS and supported Android agents. Capabilities depend on the installed agent and OS permissions.</p><button type="button" style={action} onClick={() => setTab('devices')}>Manage devices</button></section>
        <section style={card}><Globe size={22}/><h2 style={{ fontSize: 18, margin: '9px 0 5px' }}>Websites & platforms</h2><p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.55 }}>Authorize available OAuth providers and manage connected platform accounts. Other websites require their own API, OAuth, or a permitted browser session.</p><button type="button" style={action} onClick={() => setTab('platforms')}>Manage platforms</button></section>
        <section style={card}><Bot size={22}/><h2 style={{ fontSize: 18, margin: '9px 0 5px' }}>AI & API services</h2><p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.55 }}>Manage GitHub and configured OpenAI-compatible AI connections, test availability and revoke credentials.</p><button type="button" style={action} onClick={() => setTab('ai')}>Manage AI APIs</button></section>
      </div>
      <section style={{ ...card, marginTop: 16 }}>
        <h2 style={{ fontSize: 18, margin: '0 0 8px' }}>Supported connection rules</h2>
        <ul style={{ margin: 0, paddingLeft: 20, color: '#475569', lineHeight: 1.75 }}>
          <li>Website JavaScript cannot enumerate or uninstall arbitrary browser extensions. Use the browser's extension manager or an explicitly installed Shopno Agent connector.</li>
          <li>Chrome/Edge extensions can be installed from the verified store listing when published, or loaded from the official repository release for development/testing. Never install unknown extension packages.</li>
          <li>Firefox needs a separately built and signed compatible extension; Chromium packages are not automatically compatible.</li>
          <li>Any website can be automated only through an authorized API/OAuth integration or a user-approved browser tab/session. No cross-site security bypass.</li>
          <li>Remove/revoke invalidates Shopnoltd access; uninstalling a browser extension or native agent may still require confirmation in the browser/OS.</li>
        </ul>
      </section>
    </>}

    {tab === 'extensions' && <section style={card}>
      <h2 style={{ marginTop: 0 }}>Extensions & browser sessions</h2>
      <p style={{ color: '#64748b', lineHeight: 1.6 }}>Shopno Agent Browser is the tab-automation extension. Install its repository build in Chrome/Edge, open Agent Workspace, click Connect, then grant site access only for origins you approve. The separate Browser Profile connector reports presence/heartbeat only; it cannot read or control tabs.</p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 9, margin: '14px 0' }}>
        <a style={action} href="chrome://extensions/" target="_blank" rel="noreferrer">Chrome extensions <ExternalLink size={14}/></a>
        <a style={action} href="edge://extensions/" target="_blank" rel="noreferrer">Edge extensions <ExternalLink size={14}/></a>
        <a style={action} href="about:addons" target="_blank" rel="noreferrer">Firefox add-ons <ExternalLink size={14}/></a>
        <a style={action} href="https://github.com/asaduzzamanbheramara-prog/shopnoltd/tree/main/browser-extension" target="_blank" rel="noreferrer">Shopno Agent Browser source <ExternalLink size={14}/></a>
        <Link style={action} to="/automation/browser">Open Agent Workspace <ExternalLink size={14}/></Link>
      </div>
      <div style={{ padding: 12, borderRadius: 9, background: '#fffbeb', color: '#92400e', fontSize: 13, lineHeight: 1.6 }}>Do not treat a browser heartbeat as tab-control readiness. Agent Browser control is available only after authenticated WebSocket pairing, explicit origin permission, user attachment of a tab, and a successful capability test. The Browser Profile connector remains presence-only.</div>
      <p style={{ color: '#64748b', fontSize: 13 }}>Verified target for the current Manifest V3 Agent Browser source: Chrome and Edge. Other Chromium browsers require compatibility testing. Firefox needs a separate compatible build and signed release. The repository source link is a developer install, not a Web Store listing.</p>
      <button type="button" style={action} onClick={() => setTab('devices')}>Continue to device enrollment</button>
    </section>}

    {tab === 'devices' && <Devices />}
    {tab === 'platforms' && <div><OmnichannelConnections/><section style={{ ...card, marginTop: 16 }}><h2 style={{ marginTop: 0 }}>Provider directory</h2><PlatformDirectory/></section></div>}
    {tab === 'ai' && <AIConnections/>}
    <footer style={{ marginTop: 20, color: '#64748b', fontSize: 12 }}>Automation is permission-scoped. Sensitive actions such as publishing, sending messages, deleting data, changing account settings or moving money require explicit authorization and an auditable record.</footer>
  </main>
}
