import { KEYCLOAK_CLIENT_ID, KEYCLOAK_REALM, KEYCLOAK_URL, REDIRECT_URI } from '../config'
import { randomString, codeChallengeFor } from '../pkce'
import { clearAuthSession } from '../lib/authSession'
import { UserRoundPlus } from 'lucide-react'

async function startLocalSignup() {
  clearAuthSession(localStorage, sessionStorage)
  sessionStorage.setItem('shopno_auth_intent', 'sign_up')
  sessionStorage.setItem('shopno_auth_method', 'shopnoltd')
  const searchParams = new URLSearchParams(window.location.search)
  const incomingReferral = searchParams.get('ref')
  const incomingProfileCategory = searchParams.get('category')
  if (incomingReferral?.trim()) sessionStorage.setItem('pending_referral_code', incomingReferral.trim().toUpperCase())
  if (incomingProfileCategory?.trim()) sessionStorage.setItem('pending_referral_category', incomingProfileCategory.trim().toLowerCase())
  const verifier = randomString(64)
  const challenge = await codeChallengeFor(verifier)
  const state = randomString(32)

  sessionStorage.setItem('pkce_verifier', verifier)
  sessionStorage.setItem('oidc_state', state)

  const params = new URLSearchParams({
    client_id: KEYCLOAK_CLIENT_ID,
    redirect_uri: REDIRECT_URI,
    response_type: 'code',
    scope: 'openid profile email',
    state,
    code_challenge: challenge,
    code_challenge_method: 'S256',
  })

  window.location.assign(
    `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect/registrations?${params.toString()}`
  )
}

export default function Register() {
  const shell = { width: 'min(calc(100vw - 56px), 480px)' , maxWidth: 480, minWidth: 0, margin: 'clamp(24px, 7vw, 64px) auto', padding: 'clamp(16px, 4vw, 24px)', boxSizing: 'border-box', fontFamily: 'system-ui, sans-serif', color: '#0f172a' }
  const card = { width: '100%', minWidth: 0, boxSizing: 'border-box', padding: 'clamp(20px, 5vw, 34px)', border: '1px solid #e2e8f0', borderRadius: 18, background: '#fff', boxShadow: '0 12px 36px rgba(15, 23, 42, 0.07)' }
  const primary = { display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10, width: '100%', minWidth: 0, boxSizing: 'border-box', minHeight: 50, padding: '12px 16px', border: 0, borderRadius: 10, background: '#0284c7', color: '#fff', fontSize: 15, fontWeight: 650, cursor: 'pointer' }
  return (
    <main style={shell}>
      <section style={card} aria-labelledby="register-title">
        <div style={{ display: 'grid', placeItems: 'center', width: 48, height: 48, marginBottom: 20, borderRadius: 14, background: '#e0f2fe', color: '#0369a1' }}><UserRoundPlus size={25} aria-hidden="true" /></div>
        <h1 id="register-title" style={{ margin: 0, fontSize: 'clamp(25px, 5vw, 30px)', lineHeight: 1.2, letterSpacing: '-0.04em', overflowWrap: 'anywhere' }}>Create your Shopnoltd account</h1>
        <p style={{ margin: '12px 0 24px', color: '#64748b', fontSize: 14, lineHeight: 1.65 }}>Create an account with Shopnoltd.</p>
        <button type="button" onClick={startLocalSignup} style={primary}><UserRoundPlus size={18} aria-hidden="true" /> Register with Shopnoltd</button>
        <p style={{ margin: '14px 0 0', textAlign: 'center', fontSize: 13 }}><button type="button" onClick={startLocalSignup} style={{ border: 0, background: 'none', padding: 0, cursor: 'pointer', font: 'inherit', color: '#0369a1', fontWeight: 650 }}>Sign up with a social account</button></p>
        <p style={{ margin: '25px 0 0', paddingTop: 20, borderTop: '1px solid #f1f5f9', textAlign: 'center', color: '#64748b', fontSize: 13 }}>Already have an account? <a href="/login" style={{ color: '#0369a1', fontWeight: 650, textDecoration: 'none' }}>Sign in</a></p>
      </section>
      <p style={{ margin: '14px auto 0', maxWidth: 420, textAlign: 'center', color: '#94a3b8', fontSize: 11, lineHeight: 1.6 }}>By creating an account, you agree to Shopnoltd's <a href="/terms" style={{ color: '#64748b', textDecoration: 'underline' }}>Terms</a> and <a href="/privacy" style={{ color: '#64748b', textDecoration: 'underline' }}>Privacy Policy</a>.</p>
    </main>
  )
}
