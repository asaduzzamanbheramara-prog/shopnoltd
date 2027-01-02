import { Link } from 'react-router-dom'
import { useEffect, useState } from 'react'

const items = [
  { icon: '🤖', title: 'Shopnoltd AI', detail: 'Chat, choose an AI model and continue your work.', href: '/ai' },
  { icon: '▦', title: 'Dashboard', detail: 'Your account, services and activity.', href: '/dashboard' },
  { icon: '🧰', title: 'Services', detail: 'Explore Shopnoltd tools and services.', href: '/services' },
  { icon: '🌐', title: 'Domains', detail: 'Register and manage your domains.', href: '/domain-registration' },
  { icon: '💼', title: 'Work', detail: 'Explore tasks and your workspaces.', href: '/work' },
  { icon: '💳', title: 'Wallet', detail: 'View your wallet and transactions.', href: '/wallet' },
]

export default function TVHome() {
  const [signedIn, setSignedIn] = useState(false)
  useEffect(() => {
    const check = () => setSignedIn(Boolean(localStorage.getItem('shopno_token')))
    check()
    window.addEventListener('storage', check)
    return () => window.removeEventListener('storage', check)
  }, [])

  return <main style={{ minHeight: '100vh', background: 'radial-gradient(ellipse at 15% 0%, #164e63 0, #0b1220 48%, #050914 100%)', color: '#f8fafc', padding: 'clamp(22px,4vw,64px)', boxSizing: 'border-box', fontFamily: 'system-ui,sans-serif' }}>
    <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 24, flexWrap: 'wrap', marginBottom: 'clamp(30px,5vh,64px)' }}>
      <div><div style={{ fontSize: 'clamp(28px,4vw,46px)', fontWeight: 850, letterSpacing: '-.04em' }}>Shopnoltd</div><div style={{ color: '#a5f3fc', fontSize: 'clamp(14px,1.5vw,20px)' }}>Your digital world, on one screen.</div></div>
      <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        <span style={{ color: signedIn ? '#86efac' : '#cbd5e1', fontSize: 'clamp(14px,1.3vw,18px)' }}>{signedIn ? '● Signed in' : '○ Guest mode'}</span>
        <Link to={signedIn ? '/dashboard' : '/login'} style={{ color: '#07111f', background: '#67e8f9', borderRadius: 12, padding: '14px 22px', fontSize: 'clamp(16px,1.4vw,20px)', fontWeight: 800, textDecoration: 'none' }}>{signedIn ? 'Dashboard' : 'Sign in'}</Link>
      </div>
    </header>
    <section style={{ marginBottom: 28 }}>
      <div style={{ color: '#67e8f9', fontWeight: 750, letterSpacing: '.14em', fontSize: 13 }}>TV MODE</div>
      <h1 style={{ fontSize: 'clamp(30px,5vw,60px)', lineHeight: 1.08, margin: '12px 0', maxWidth: 900 }}>Everything you need. Easy to reach.</h1>
      <p style={{ color: '#cbd5e1', fontSize: 'clamp(16px,1.8vw,23px)', maxWidth: 850, lineHeight: 1.5 }}>Use your TV remote to move between Shopnoltd services. Select a card to open it.</p>
    </section>
    <nav aria-label="Shopnoltd TV navigation" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,300px),1fr))', gap: 'clamp(14px,2vw,24px)' }}>
      {items.map(item => <Link key={item.href} to={item.href} style={{ display: 'flex', gap: 20, alignItems: 'center', minHeight: 128, padding: 'clamp(18px,2.5vw,30px)', boxSizing: 'border-box', border: '2px solid #334155', borderRadius: 20, background: 'rgba(15,23,42,.88)', color: 'inherit', textDecoration: 'none', outlineOffset: 5 }} onFocus={e => { e.currentTarget.style.borderColor = '#67e8f9'; e.currentTarget.style.background = '#164e63' }} onBlur={e => { e.currentTarget.style.borderColor = '#334155'; e.currentTarget.style.background = 'rgba(15,23,42,.88)' }}>
        <span aria-hidden="true" style={{ fontSize: 'clamp(34px,4vw,52px)', width: 64, textAlign: 'center' }}>{item.icon}</span>
        <span><strong style={{ display: 'block', fontSize: 'clamp(21px,2.2vw,30px)', marginBottom: 8 }}>{item.title}</strong><span style={{ display: 'block', color: '#cbd5e1', fontSize: 'clamp(14px,1.4vw,18px)', lineHeight: 1.4 }}>{item.detail}</span></span>
        <span aria-hidden="true" style={{ marginLeft: 'auto', color: '#67e8f9', fontSize: 30 }}>›</span>
      </Link>)}
    </nav>
    <footer style={{ display: 'flex', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap', marginTop: 42, color: '#94a3b8', fontSize: 'clamp(13px,1.2vw,16px)' }}>
      <span>Shopnoltd · TV-friendly navigation</span><Link to="/" style={{ color: '#a5f3fc' }}>Open full website</Link>
    </footer>
  </main>
}
