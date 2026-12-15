import React from 'react'

const sections = [
  {
    eyebrow: '01 · EXECUTIVE READOUT',
    title: 'Not ready for production promotion.',
    body: 'The website-first Auto Connect flow is reviewable, but the gateway still passes a short-lived pairing secret back to browser code. Production should remain unchanged until that boundary is redesigned.',
    tone: 'warning',
  },
  {
    eyebrow: '02 · REVIEW SCOPE',
    title: 'What was reviewed',
    items: [
      ['Feature branch', 'Compared feat/website-first-auto-connect with current main.'],
      ['Production main', 'Checked what the live release contains today.'],
      ['Release workflow', 'Traced the protected main and GitOps promotion path.'],
      ['Device gateway', 'Inspected pairing, secret handling, and browser responses.'],
      ['Registry and UI', 'Compared device registry and portal changes with newer main code.'],
      ['Live website', 'Reviewed the public site at shopnoltd.dpdns.org.'],
    ],
  },
  {
    eyebrow: '03 · CONFIRMED STATE',
    title: 'The branch is ahead functionally, but behind structurally.',
    table: [
      ['Auto Connect flow', 'Implemented on the feature branch', 'Not in the current main release'],
      ['Foundation PR', 'Merged earlier; branch continues from it', 'Baseline that promotion targets'],
      ['Relationship to main', 'Predates many newer main changes', 'Holds newer production code'],
      ['Release status', 'Reviewable, not deployed', 'Serves shopnoltd.dpdns.org'],
    ],
  },
  {
    eyebrow: '04 · RELEASE PATH',
    title: 'The safe promotion path',
    steps: [
      ['01', 'Reconcile with main', 'Rebase or port the branch onto current main.'],
      ['02', 'Resolve conflicts', 'Settle gateway, registry, and UI differences without dropping newer code.'],
      ['03', 'Pass security review', 'Remove the pairing-secret exposure before anything moves.'],
      ['04', 'Merge via protected flow', 'Land the change through a reviewed pull request.'],
      ['05', 'Deploy and verify', 'Release through GitOps and retest the live flow.'],
    ],
  },
  {
    eyebrow: '05 · SECURITY BLOCKER',
    title: 'Short-lived is not the same as safe.',
    body: 'A short lifetime limits replay; it does not stop a secret being read while it is live. Anything returned to the page can be read, logged, or replayed by the client.',
    callout: 'Required outcome: the pairing secret is never returned to browser code. Pairing completes through a server-side exchange with the device gateway.',
    tone: 'warning',
  },
  {
    eyebrow: '06 · MERGE RISK',
    title: 'A direct merge is unsafe.',
    risks: [
      ['Device gateway', 'Pairing and secret-handling changes overlap newer main logic.', 'Could carry the exposure into production or revert working main behavior.'],
      ['Device registry', 'Registration and lookup code has moved on since the branch.', 'Could create two divergent registry paths.'],
      ['Portal UI', 'Devices screens and routes were reworked in main.', 'Could overwrite newer production UI with older branch markup.'],
    ],
  },
  {
    eyebrow: '07 · REMEDIATION',
    title: 'Five gates to a release candidate',
    steps: [
      ['01', 'Redesign secret handling', 'No pairing secret in any browser response, log, or client state.'],
      ['02', 'Port onto current main', 'No main commit is reverted while conflicts are resolved.'],
      ['03', 'Add regression and security tests', 'CI fails whenever a pairing secret reaches the client.'],
      ['04', 'Stage the flow', 'Website-first pairing passes end to end outside production.'],
      ['05', 'Promote through protection', 'Reviewed PR, GitOps deployment, and live verification.'],
    ],
  },
  {
    eyebrow: '08 · GO-LIVE CHECKLIST',
    title: 'Evidence required before promotion',
    checks: [
      ['Code', 'Branch rebased onto main; no main commits reverted.'],
      ['Security', 'No secret in client responses; pairing tests run in CI.'],
      ['Deployment', 'Staging flow passes; release goes through a reviewed PR.'],
      ['User flow', 'Pairing completes end to end; enrollment limitation is documented.'],
    ],
  },
  {
    eyebrow: '09 · DECISION',
    title: 'Hold production at its current release.',
    body: 'The one non-deferred decision is to keep the live site unchanged until the pairing-secret exposure is removed and verified. Everything else is engineering work toward that gate.',
    callout: 'Immediate next actions: redesign secret handling · port onto current main · return with staging evidence.',
    tone: 'safe',
  },
]

const palette = {
  ink: '#0f172a',
  text: '#334155',
  muted: '#64748b',
  bg: '#f8fafc',
  surface: '#ffffff',
  line: '#e2e8f0',
  teal: '#0f766e',
  amber: '#a15c05',
  amberFill: '#fff7ed',
  tealFill: '#f0fdfa',
}

function Section({ section, index }) {
  const accent = section.tone === 'warning' ? palette.amber : palette.teal
  const fill = section.tone === 'warning' ? palette.amberFill : section.tone === 'safe' ? palette.tealFill : palette.surface
  return (
    <section id={`review-${index + 1}`} style={{ ...styles.section, borderTopColor: accent }}>
      <div style={styles.sectionHead}>
        <span style={{ ...styles.eyebrow, color: accent }}>{section.eyebrow}</span>
        <span style={styles.pageNo}>{String(index + 1).padStart(2, '0')}</span>
      </div>
      <h2 style={styles.sectionTitle}>{section.title}</h2>
      {section.body && <p style={styles.body}>{section.body}</p>}
      {section.callout && <div style={{ ...styles.callout, borderLeftColor: accent, background: fill }}>{section.callout}</div>}
      {section.items && <div style={styles.grid}>{section.items.map(([label, text]) => <article key={label} style={styles.card}><strong style={styles.cardTitle}>{label}</strong><p style={styles.cardText}>{text}</p></article>)}</div>}
      {section.table && <div style={styles.table}><div style={styles.tableHeader}><span>Dimension</span><span>Feature branch</span><span>Current main / live</span></div>{section.table.map((row) => <div style={styles.tableRow} key={row[0]}>{row.map((cell, i) => <span key={cell} style={i === 0 ? styles.tableLabel : styles.tableCell}>{cell}</span>)}</div>)}</div>}
      {section.steps && <div style={styles.steps}>{section.steps.map(([number, label, text]) => <article key={number} style={styles.step}><span style={{ ...styles.stepNumber, color: accent }}>{number}</span><div><strong style={styles.stepTitle}>{label}</strong><p style={styles.stepText}>{text}</p></div></article>)}</div>}
      {section.risks && <div style={styles.riskGrid}>{section.risks.map(([area, collision, risk]) => <article key={area} style={styles.riskCard}><strong style={styles.cardTitle}>{area}</strong><p style={styles.cardText}>{collision}</p><div style={styles.riskLine}>{risk}</div></article>)}</div>}
      {section.checks && <div style={styles.checkGrid}>{section.checks.map(([label, text]) => <article key={label} style={styles.check}><span style={{ ...styles.checkMark, color: accent }}>✓</span><div><strong style={styles.cardTitle}>{label}</strong><p style={styles.cardText}>{text}</p></div></article>)}</div>}
    </section>
  )
}

export default function ReleaseReadiness() {
  return <main style={styles.page}>
    <header style={styles.hero}>
      <div style={styles.topline}><span>RELEASE READINESS REVIEW</span><span>~/shopnoltd/release</span></div>
      <div style={styles.rule} />
      <p style={styles.kicker}>SHOPNOLTD WEBSITE</p>
      <h1 style={styles.heroTitle}>Release<br />Readiness</h1>
      <p style={styles.heroSub}>Confirmed findings, release blockers, and the safest fix path for the website-first Auto Connect flow.</p>
      <div style={styles.heroMeta}>shopnoltd.dpdns.org · asaduzzamanbheramara-prog/shopnoltd · December 2026</div>
    </header>
    <nav aria-label="Release review sections" style={styles.toc}>{sections.map((section, index) => <a href={`#review-${index + 1}`} key={section.eyebrow} style={styles.tocLink}>{String(index + 1).padStart(2, '0')} {section.eyebrow.split(' · ')[1]}</a>)}</nav>
    {sections.map((section, index) => <Section key={section.eyebrow} section={section} index={index} />)}
    <footer style={styles.footer}>Assessment, not a deployment record. <a href="https://shopnoltd.dpdns.org/" style={styles.footerLink}>Return to Shopnoltd</a></footer>
  </main>
}

const styles = {
  page: { background: palette.bg, color: palette.ink, minHeight: '100vh', fontFamily: 'Inter, system-ui, sans-serif', paddingBottom: 64 },
  hero: { maxWidth: 1120, margin: '0 auto', padding: '32px 24px 72px' },
  topline: { display: 'flex', justifyContent: 'space-between', gap: 20, color: palette.muted, fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 12, letterSpacing: '.08em', textTransform: 'uppercase' },
  rule: { height: 3, background: palette.ink, margin: '22px 0 70px' },
  kicker: { color: palette.teal, fontWeight: 800, letterSpacing: '.12em', fontSize: 13, margin: 0 },
  heroTitle: { fontSize: 'clamp(56px, 10vw, 112px)', lineHeight: .9, letterSpacing: '-.07em', margin: '20px 0 34px', fontWeight: 800 },
  heroSub: { maxWidth: 650, color: palette.text, fontSize: 'clamp(20px, 3vw, 28px)', lineHeight: 1.35, margin: 0 },
  heroMeta: { marginTop: 52, paddingTop: 18, borderTop: `1px solid ${palette.line}`, color: palette.muted, fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 13 },
  toc: { maxWidth: 1120, margin: '0 auto 30px', padding: '0 24px', display: 'flex', flexWrap: 'wrap', gap: 8 },
  tocLink: { color: palette.teal, border: `1px solid ${palette.line}`, background: palette.surface, textDecoration: 'none', padding: '8px 10px', fontSize: 12, fontWeight: 700 },
  section: { maxWidth: 1120, margin: '0 auto 28px', padding: '28px 24px 42px', borderTop: '4px solid', background: palette.surface, boxSizing: 'border-box' },
  sectionHead: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 20 },
  eyebrow: { fontSize: 12, fontWeight: 800, letterSpacing: '.1em' },
  pageNo: { color: palette.muted, fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 13 },
  sectionTitle: { fontSize: 'clamp(30px, 5vw, 52px)', lineHeight: 1.02, letterSpacing: '-.045em', margin: '20px 0 18px', maxWidth: 850 },
  body: { color: palette.text, fontSize: 20, lineHeight: 1.55, maxWidth: 820, margin: 0 },
  callout: { marginTop: 26, borderLeft: '4px solid', padding: '20px 22px', color: palette.text, fontSize: 18, lineHeight: 1.5, fontWeight: 650 },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 12, marginTop: 26 },
  card: { border: `1px solid ${palette.line}`, padding: 18, minHeight: 110 },
  cardTitle: { display: 'block', fontSize: 17, color: palette.ink, marginBottom: 8 },
  cardText: { color: palette.text, fontSize: 16, lineHeight: 1.45, margin: 0 },
  table: { marginTop: 26, border: `1px solid ${palette.line}`, overflowX: 'auto' },
  tableHeader: { display: 'grid', gridTemplateColumns: '1.1fr 1.5fr 1.5fr', minWidth: 760, gap: 0, background: palette.ink, color: palette.surface, fontWeight: 700, fontSize: 14, padding: '14px 16px' },
  tableRow: { display: 'grid', gridTemplateColumns: '1.1fr 1.5fr 1.5fr', minWidth: 760, borderTop: `1px solid ${palette.line}`, fontSize: 15, lineHeight: 1.4 },
  tableLabel: { padding: '14px 16px', fontWeight: 750 },
  tableCell: { padding: '14px 16px', color: palette.text },
  steps: { display: 'grid', gap: 0, marginTop: 22 },
  step: { display: 'grid', gridTemplateColumns: '58px 1fr', gap: 14, padding: '18px 0', borderBottom: `1px solid ${palette.line}` },
  stepNumber: { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontWeight: 800, fontSize: 18 },
  stepTitle: { fontSize: 19 },
  stepText: { margin: '5px 0 0', color: palette.text, fontSize: 17, lineHeight: 1.45 },
  riskGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 12, marginTop: 24 },
  riskCard: { border: `1px solid ${palette.line}`, padding: 18 },
  riskLine: { marginTop: 16, paddingTop: 14, borderTop: `1px solid ${palette.line}`, color: palette.amber, fontSize: 15, lineHeight: 1.45 },
  checkGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: 12, marginTop: 24 },
  check: { display: 'flex', gap: 12, border: `1px solid ${palette.line}`, padding: 18 },
  checkMark: { fontSize: 22, fontWeight: 800 },
  footer: { maxWidth: 1120, margin: '44px auto 0', padding: '0 24px', color: palette.muted, fontSize: 13 },
  footerLink: { color: palette.teal, marginLeft: 10 },
}
