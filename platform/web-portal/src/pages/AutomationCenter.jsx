import { Link } from 'react-router-dom'
import {
  Activity, ArrowUpRight, Bot, BriefcaseBusiness, Building2, Cloud,
  Globe2, HardDrive, Mail, Megaphone, MonitorPlay, Network,
  RadioTower, Share2, ShieldCheck, Smartphone, Store, Workflow,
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
    description: 'Use an isolated browser session with task progress, screenshots and approval prompts when the browser service is connected.',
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

function ActionCard({ item }) {
  const Icon = item.icon
  return (
    <Link to={item.to} style={{ ...panel, color: 'inherit', textDecoration: 'none', display: 'flex', flexDirection: 'column', gap: 10, transition: 'border-color .15s ease' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', width: 40, height: 40, borderRadius: 12, background: '#eff6ff', color: '#1d4ed8' }}><Icon size={21} /></span>
        <ArrowUpRight size={18} color="#64748b" />
      </div>
      <strong style={{ fontSize: 17 }}>{item.title}</strong>
      <span style={muted}>{item.description}</span>
      <span style={{ ...pill(item.tone), alignSelf: 'flex-start' }}>{item.status}</span>
    </Link>
  )
}

export default function AutomationCenter() {
  return (
    <main style={{ maxWidth: 1180, margin: '0 auto', padding: '28px 18px 56px', color: 'var(--text-primary, #172033)' }}>
      <header style={{ marginBottom: 22 }}>
        <p style={{ ...muted, fontWeight: 800, letterSpacing: '.1em', textTransform: 'uppercase' }}>Shopnoltd · Control Center</p>
        <h1 style={{ fontSize: 'clamp(28px, 4vw, 42px)', margin: '7px 0' }}>Shopnoltd AI Operator</h1>
        <p style={{ ...muted, maxWidth: 820 }}>একটি Control Center থেকে Shopnoltd website, connected computers, browser sessions, cloud services এবং development operations পরিচালনার প্রবেশদ্বার। প্রতিটি সংযোগের প্রকৃত readiness আলাদা করে দেখানো হবে—শুধু link বা catalogue entry কোনো live control-এর প্রমাণ নয়।</p>
      </header>


      <section aria-label="Unified operator workspaces" style={{ marginBottom: 20 }}>
        <div style={{ ...panel, marginBottom: 12, background: 'linear-gradient(135deg, var(--surface, #fff), #eff6ff)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <Bot size={22} color="#1d4ed8" />
            <h2 style={{ margin: 0, fontSize: 21 }}>Unified Operator Workspaces</h2>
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
              <strong>{title}</strong><span style={{ ...muted, display: 'block', marginTop: 4 }}>{detail}</span>
              <span style={{ ...pill('planned'), marginTop: 8 }}>Agent/API integration required</span>
            </div>)}
          </div>
          <p style={muted}>এই workspace-এর live controls চালু হবে Shopnoltd-এর নিজস্ব authenticated API ও enrolled device agents দিয়ে। এখনকার UI কোনো terminal command চালায় না বা remote screen access-এর ভান করে না।</p>
          <Link to="/devices" style={{ display: 'inline-flex', marginTop: 4, fontWeight: 700 }}>Connect and manage Shopnoltd computers →</Link>
        </div>
      </section>

      <section aria-label="Automation controls" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 12 }}>
        {controls.map(item => <ActionCard key={item.title} item={item} />)}
      </section>


      <section aria-label="Browser extension download" style={{ ...panel, marginTop: 18, display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) auto', alignItems: 'center', gap: 16 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}><MonitorPlay size={20} /><h2 style={{ margin: 0, fontSize: 20 }}>Shopnoltd Browser Session Connector</h2></div>
          <p style={{ ...muted, marginBottom: 8 }}>Install the Chrome / Edge extension to pair this browser profile with your Shopnoltd device record and report connection presence. It does not read or control tabs, pages, files or the host computer.</p>
          <p style={{ ...muted, marginTop: 0 }}>Version 0.1.1 · Free · Chromium Manifest V3 · One-time pairing from the Devices page</p>
          <Link to="/devices" style={{ color: '#0369a1', fontWeight: 700, fontSize: 13 }}>Open Devices to create a pairing code →</Link>
        </div>
        <a href="/browser-session-connector-0.1.1.zip" download="Shopnoltd-Browser-Session-Connector-0.1.1.zip" style={{ display: 'inline-flex', justifyContent: 'center', alignItems: 'center', gap: 8, padding: '12px 18px', borderRadius: 10, background: '#0369a1', color: 'white', fontWeight: 800, textDecoration: 'none', whiteSpace: 'nowrap' }}>↓ Download ZIP</a>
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
          <div><h2 style={{ margin: 0, fontSize: 23 }}>Previous Shopnoltd tasks</h2><p style={muted}>These links bring the earlier product work into one workspace. Provider-specific actions remain gated by connection, permission, payment and test readiness.</p></div>
          <Link to="/platforms" style={{ fontWeight: 700, fontSize: 13 }}>Browse provider catalogue →</Link>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(235px, 1fr))', gap: 12 }}>
          {modules.map(item => {
            const Icon = item.icon
            return <Link key={item.title} to={item.to} style={{ ...panel, color: 'inherit', textDecoration: 'none', display: 'flex', gap: 12, alignItems: 'flex-start' }}>
              <Icon size={20} color="#2563eb" style={{ flex: '0 0 auto', marginTop: 2 }} />
              <span><strong>{item.title}</strong><span style={{ ...muted, display: 'block', marginTop: 5 }}>{item.detail}</span></span>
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
