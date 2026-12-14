import { Link } from 'react-router-dom'

const THREECX_URL = 'https://1240.3cx.cloud/'

const styles = {
  page: { maxWidth: 1180, margin: '0 auto', padding: 'clamp(22px,5vw,48px) clamp(14px,4vw,24px) 76px', boxSizing: 'border-box', fontFamily: 'system-ui,sans-serif', color: '#0f172a' },
  hero: { padding: 'clamp(26px,5vw,52px)', borderRadius: 24, background: 'linear-gradient(135deg,#082f49,#0369a1 58%,#0ea5e9)', color: '#fff' },
  eyebrow: { display: 'inline-flex', padding: '6px 10px', borderRadius: 999, background: 'rgba(255,255,255,.14)', fontSize: 13, fontWeight: 700, letterSpacing: '.03em' },
  button: { display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 8, minHeight: 44, padding: '11px 17px', borderRadius: 10, fontWeight: 800, textDecoration: 'none', boxSizing: 'border-box' },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,230px),1fr))', gap: 14, marginTop: 22 },
  card: { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 16, padding: 20, boxShadow: '0 3px 12px rgba(15,23,42,.045)' },
  muted: { color: '#64748b', lineHeight: 1.65, marginBottom: 0 },
  section: { marginTop: 24, padding: 'clamp(18px,3vw,26px)', borderRadius: 16, background: '#fff', border: '1px solid #e2e8f0' },
}

function Feature({ icon, title, children }) {
  return <article style={styles.card}>
    <div aria-hidden="true" style={{ fontSize: 28 }}>{icon}</div>
    <h2 style={{ fontSize: 19, margin: '9px 0 7px' }}>{title}</h2>
    <p style={styles.muted}>{children}</p>
  </article>
}

export default function Phone() {
  return (
    <main style={styles.page}>
      <section style={styles.hero}>
        <div style={{ maxWidth: 820 }}>
          <span style={styles.eyebrow}>SHOPNOLTD • BUSINESS COMMUNICATIONS</span>
          <div aria-hidden="true" style={{ fontSize: 46, marginTop: 16 }}>☎</div>
          <h1 style={{ fontSize: 'clamp(36px,7vw,62px)', lineHeight: 1.05, margin: '10px 0 16px' }}>Shopnoltd Phone</h1>
          <p style={{ fontSize: 'clamp(16px,2.1vw,20px)', lineHeight: 1.7, maxWidth: 720, margin: 0, color: '#e0f2fe' }}>
            Open your Shopnoltd 3CX phone system for business calls, team availability, chat and meetings. Manage the phone service in 3CX; connect supported accounts to Shopnoltd separately.
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 25 }}>
            <a href={THREECX_URL} target="_blank" rel="noopener noreferrer" style={{ ...styles.button, background: '#fff', color: '#075985' }}>Open 3CX Web Client <span aria-hidden="true">↗</span></a>
            <Link to="/connections" style={{ ...styles.button, border: '1px solid rgba(255,255,255,.65)', color: '#fff' }}>Manage connected accounts</Link>
          </div>
          <p style={{ margin: '14px 0 0', fontSize: 13, color: '#e0f2fe' }}>3CX opens in a separate browser tab. Sign in on the official 3CX page; Shopnoltd does not collect your 3CX password.</p>
        </div>
      </section>

      <section style={styles.grid} aria-label="Phone features">
        <Feature icon="📞" title="Business calling">Use the 3CX Web Client for calling features enabled for your extension and phone-system plan.</Feature>
        <Feature icon="👥" title="Team & extensions">View colleagues, extension availability and internal communication in the 3CX system, subject to your account permissions.</Feature>
        <Feature icon="💬" title="Messaging">Use chat and messaging features that are enabled by your 3CX administrator and subscription.</Feature>
        <Feature icon="🎥" title="Meetings">Access supported audio and video meeting features through the 3CX Web Client.</Feature>
      </section>

      <section style={styles.section}>
        <h2 style={{ marginTop: 0 }}>Shopnoltd connection status</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,260px),1fr))', gap: 14 }}>
          <div style={{ padding: 16, borderRadius: 12, background: '#f0f9ff', border: '1px solid #bae6fd' }}>
            <strong>3CX Web Client</strong>
            <p style={{ ...styles.muted, marginTop: 7 }}>Available through the external 3CX sign-in. Your live extension and call status are shown by 3CX after you sign in.</p>
            <a href={THREECX_URL} target="_blank" rel="noopener noreferrer" style={{ display: 'inline-block', marginTop: 12, color: '#0369a1', fontWeight: 800 }}>Open 3CX ↗</a>
          </div>
          <div style={{ padding: 16, borderRadius: 12, background: '#fff7ed', border: '1px solid #fed7aa' }}>
            <strong>Shopnoltd CRM call sync</strong>
            <p style={{ ...styles.muted, marginTop: 7 }}>Not verified as active. Call events, click-to-call and customer timeline sync require validated 3CX Call Control/API access, tenant permissions and a tested Shopnoltd adapter.</p>
            <Link to="/connections" style={{ display: 'inline-block', marginTop: 12, color: '#9a3412', fontWeight: 800 }}>Review integrations →</Link>
          </div>
        </div>
        <p style={{ ...styles.muted, marginTop: 16 }}>A Shopnoltd account connection does not itself activate calling or authorize call placement. Provider permissions and any required user approval remain in force.</p>
      </section>

      <section style={styles.section}>
        <h2 style={{ marginTop: 0 }}>Phone numbers and external calling</h2>
        <p style={styles.muted}>A public telephone number and calls to ordinary mobile or landline numbers require a configured SIP trunk or DID provider, plus the appropriate 3CX plan and administrator setup. The Shopnoltd website does not create or assign a telephone number.</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 18 }}>
          <Link to="/dashboard" style={{ ...styles.button, background: '#0f172a', color: '#fff' }}>Open Shopnoltd dashboard</Link>
          <Link to="/services" style={{ ...styles.button, background: '#f1f5f9', color: '#0f172a' }}>Explore services</Link>
        </div>
      </section>
    </main>
  )
}
