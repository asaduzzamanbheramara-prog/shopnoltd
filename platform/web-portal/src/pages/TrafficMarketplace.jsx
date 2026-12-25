import React from 'react'
import { Link } from 'react-router-dom'

const plans = [
  { name: 'Starter', fit: 'For a first campaign', detail: 'A focused test campaign with a defined audience and a review before launch.' },
  { name: 'Growth', fit: 'For ongoing promotion', detail: 'A broader campaign brief with country, device and channel preferences.' },
  { name: 'Custom', fit: 'For larger campaigns', detail: 'A tailored proposal for multiple markets, campaign objectives or publisher requirements.' },
]
const channels = [
  ['Publisher websites', 'Contextual placements on approved publisher inventory.'],
  ['Search advertising', 'Intent-led campaigns through eligible advertising providers.'],
  ['Social advertising', 'Audience campaigns through supported social ad platforms.'],
  ['Creator partnerships', 'Clearly disclosed creator and publisher collaborations.'],
  ['Newsletters', 'Permission-based email placements with compliant unsubscribe controls.'],
]
const section = { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 16, padding: 22 }
const primary = { display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: '12px 18px', borderRadius: 10, background: '#0369a1', color: '#fff', textDecoration: 'none', fontWeight: 750 }
const secondary = { display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: '11px 17px', borderRadius: 10, border: '1px solid #cbd5e1', color: '#0f172a', textDecoration: 'none', fontWeight: 700 }

export default function TrafficMarketplace() {
  return <main style={{ background: '#f8fafc', color: '#0f172a', minHeight: '80vh' }}>
    <section style={{ maxWidth: 1160, margin: '0 auto', padding: '64px 20px 42px' }}>
      <div style={{ color: '#0369a1', fontWeight: 800, letterSpacing: '.1em', textTransform: 'uppercase', fontSize: 13 }}>Shopnoltd Growth Marketplace</div>
      <h1 style={{ maxWidth: 820, fontSize: 'clamp(36px,6vw,58px)', lineHeight: 1.06, margin: '14px 0' }}>Reach the right audience. Grow with measurable campaigns.</h1>
      <p style={{ maxWidth: 760, color: '#475569', fontSize: 18, lineHeight: 1.7 }}>Plan website promotion across approved publisher, search, social, creator and newsletter channels. Submit your campaign brief, choose target markets and follow its review status from your Shopnoltd workspace.</p>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 26 }}>
        <Link to="/login" style={primary}>Start a campaign</Link>
        <Link to="/traffic/publish" style={secondary}>Become a publisher</Link>
        <a href="#how-it-works" style={secondary}>How it works</a>
      </div>
      <div role="status" style={{ ...section, marginTop: 30, borderColor: '#f59e0b', background: '#fffbeb' }}>
        <strong>Shopnoltd Growth Marketplace is OPEN.</strong>
        <p style={{ margin: '7px 0 0', color: '#78350f', lineHeight: 1.6 }}>Advertiser campaign planning, publisher applications, website verification and inventory review are available. Live paid delivery will open after publisher supply, consent, fraud controls, event accounting and billing pass verification.</p>
      </div>
    </section>
    <section style={{ maxWidth: 1160, margin: '0 auto', padding: '12px 20px 54px' }}>
      <h2 style={{ fontSize: 30, marginBottom: 8 }}>Choose a campaign approach</h2>
      <p style={{ color: '#64748b', marginTop: 0 }}>Request a proposal. Final pricing and availability are confirmed after inventory and targeting review.</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(230px,1fr))', gap: 16 }}>
        {plans.map((plan, i) => <article key={plan.name} style={{ ...section, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ color: '#0369a1', fontWeight: 800 }}>{plan.fit}</div>
          <h3 style={{ fontSize: 24, margin: 0 }}>{plan.name}</h3>
          <p style={{ color: '#475569', lineHeight: 1.6, flex: 1 }}>{plan.detail}</p>
          <Link to="/login" style={secondary}>Request {plan.name} proposal</Link>
        </article>)}
      </div>
    </section>
    <section style={{ background: '#0f172a', color: '#fff' }}>
      <div style={{ maxWidth: 1160, margin: '0 auto', padding: '48px 20px' }}>
        <h2 style={{ fontSize: 30, marginTop: 0 }}>Promotion channels</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 14 }}>
          {channels.map(([name, detail]) => <article key={name} style={{ border: '1px solid #334155', borderRadius: 12, padding: 18 }}>
            <h3 style={{ marginTop: 0 }}>{name}</h3><p style={{ color: '#cbd5e1', lineHeight: 1.6, marginBottom: 0 }}>{detail}</p>
          </article>)}
        </div>
      </div>
    </section>
    <section id="how-it-works" style={{ maxWidth: 1160, margin: '0 auto', padding: '52px 20px' }}>
      <h2 style={{ fontSize: 30 }}>How it works</h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 16 }}>
        {[
          ['01 · Create your brief', 'Sign in, apply for an advertiser profile and describe your website, objective and audience.'],
          ['02 · Review and proposal', 'Our team reviews the request, target countries, suitable channels, availability and proposed budget.'],
          ['03 · Track approved work', 'Follow approval and campaign status in your workspace. Delivery reporting becomes available only after verified supply and measurement are enabled.'],
        ].map(([title, detail]) => <article key={title} style={section}><h3>{title}</h3><p style={{ color: '#475569', lineHeight: 1.65 }}>{detail}</p></article>)}
      </div>
    </section>
    <section style={{ maxWidth: 1160, margin: '0 auto', padding: '0 20px 64px' }}>
      <div style={{ ...section, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 20, flexWrap: 'wrap' }}>
        <div><h2 style={{ margin: '0 0 8px' }}>Ready to plan your next campaign?</h2><p style={{ margin: 0, color: '#64748b' }}>Create an advertiser profile and submit a campaign brief.</p></div>
        <Link to="/login" style={primary}>Continue to Shopnoltd</Link>
      </div>
    </section>
  </main>
}
