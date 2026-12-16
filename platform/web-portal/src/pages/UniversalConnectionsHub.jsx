import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Cable, Monitor, Puzzle, Globe, Bot, ShieldCheck, ExternalLink, RefreshCw } from 'lucide-react'
import Devices from './Devices'
import AIConnections from './AIConnections'
import OmnichannelConnections from './OmnichannelConnections'
import PlatformDirectory from './PlatformDirectory'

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
        <p style={{ margin: '8px 0 0', color: '#475569', lineHeight: 1.6 }}>You are the Platform Owner / Super Admin. Internal staff and external customers use their own Shopnoltd accounts and workspaces. Shopnoltd AI runs as a separate service identity. ChatGPT is an external assistant/provider, not a fabricated Shopnoltd user.</p>
      </section>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(235px,1fr))', gap: 12 }}>
        <section style={card}><Puzzle size={22}/><h2 style={{ fontSize: 18, margin: '9px 0 5px' }}>Browser extensions</h2><p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.55 }}>Install Shopno Agent or other explicitly supported connectors. Inspect browser extension settings, pair, reconnect or revoke supported integrations.</p><button type="button" style={action} onClick={() => setTab('extensions')}>Manage browser</button></section>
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
      <p style={{ color: '#64748b', lineHeight: 1.6 }}>A normal website cannot list or remove all installed extensions. Open the browser's own manager, then pair Shopno Agent using its supported website flow. Browser extension IDs and permissions must match the signed release.</p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 9, margin: '14px 0' }}>
        <a style={action} href="chrome://extensions/" target="_blank" rel="noreferrer">Chrome extensions <ExternalLink size={14}/></a>
        <a style={action} href="edge://extensions/" target="_blank" rel="noreferrer">Edge extensions <ExternalLink size={14}/></a>
        <a style={action} href="about:addons" target="_blank" rel="noreferrer">Firefox add-ons <ExternalLink size={14}/></a>
        <a style={action} href="https://github.com/asaduzzamanbheramara-prog/shopnoltd/tree/main/browser-extension" target="_blank" rel="noreferrer">Shopno Agent source <ExternalLink size={14}/></a>
      </div>
      <div style={{ padding: 12, borderRadius: 9, background: '#fffbeb', color: '#92400e', fontSize: 13, lineHeight: 1.6 }}>Current connection state is not inferred from extension presence alone. The existing browser-session connector and Agent Browser are different integrations; full tab automation is shown only after authenticated pairing and a successful capability test.</div>
      <p style={{ color: '#64748b', fontSize: 13 }}>Supported browser families: Chrome, Edge and other Chromium browsers only where the signed Manifest V3 build and required APIs are verified. Firefox support remains separate and must be published/tested before being marked available.</p>
      <button type="button" style={action} onClick={() => setTab('devices')}>Continue to device enrollment</button>
    </section>}

    {tab === 'devices' && <Devices />}
    {tab === 'platforms' && <div><OmnichannelConnections/><section style={{ ...card, marginTop: 16 }}><h2 style={{ marginTop: 0 }}>Provider directory</h2><PlatformDirectory/></section></div>}
    {tab === 'ai' && <AIConnections/>}
    <footer style={{ marginTop: 20, color: '#64748b', fontSize: 12 }}>Automation is permission-scoped. Sensitive actions such as publishing, sending messages, deleting data, changing account settings or moving money require explicit authorization and an auditable record.</footer>
  </main>
}
