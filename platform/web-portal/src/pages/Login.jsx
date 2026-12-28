import { useState } from 'react'
import { KEYCLOAK_CLIENT_ID, KEYCLOAK_REALM, KEYCLOAK_URL, REDIRECT_URI } from '../config'
import { randomString, codeChallengeFor } from '../pkce'
import { clearAuthSession } from '../lib/authSession'

// Shopnoltd-native sign-in: do not send users to a social identity provider.
async function startLogin(forceLogin = true) {
  clearAuthSession(localStorage, sessionStorage)
  sessionStorage.setItem('shopno_auth_intent', 'login')
  sessionStorage.setItem('shopno_auth_method', 'shopnoltd')
  const verifier = randomString(64)
  const challenge = await codeChallengeFor(verifier)
  const state = randomString(32)

  sessionStorage.setItem('pkce_verifier', verifier)
  sessionStorage.setItem('oidc_state', state)

  const paramsIn = new URLSearchParams(window.location.search)
  const incomingDomain = paramsIn.get('domain')
  const next = paramsIn.get('next')

  if (incomingDomain) {
    const value = incomingDomain
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9.-]/g, '')

    if (value) sessionStorage.setItem('pending_domain', value)
  }

  if (next && next.startsWith('/') && !next.startsWith('//')) {
    sessionStorage.setItem('post_login_next', next)
  }

  const params = new URLSearchParams({
    client_id: KEYCLOAK_CLIENT_ID,
    redirect_uri: REDIRECT_URI,
    response_type: 'code',
    scope: 'openid profile email',
    state,
    code_challenge: challenge,
    code_challenge_method: 'S256',
    prompt: forceLogin ? 'login' : 'none',
  })

  window.location.assign(
    `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect/auth?${params.toString()}`
  )
}

export default function Login() {
  const [error, setError] = useState('')
  const continueLogin = () => {
    startLogin(true).catch((err) => {
      setError(err?.message || 'Unable to start secure sign-in. Please try again.')
    })
  }

  return (
    <main style={{ maxWidth: 520, width: '100%', margin: 'clamp(28px, 8vw, 60px) auto', padding: 'clamp(20px, 5vw, 32px)', fontFamily: 'system-ui, sans-serif', boxSizing: 'border-box' }}>
      <h1>Sign in to Shopnoltd</h1>
      <p style={{ color: '#64748b' }}>Use your Shopnoltd email address and password.</p>
      {error && <p role='alert' style={{ color: '#b91c1c' }}>{error}</p>}
      <button onClick={continueLogin} style={{ width: '100%', padding: 14, marginTop: 18, border: 0, borderRadius: 8, background: '#0ea5e9', color: 'white', fontSize: 16, cursor: 'pointer' }}>
        Continue with Shopnoltd
      </button>
      <p style={{ marginTop: 18, textAlign: 'center' }}><a href={KEYCLOAK_URL.replace(/\/$/, '') + '/realms/' + encodeURIComponent(KEYCLOAK_REALM) + '/login-actions/reset-credentials?client_id=' + encodeURIComponent(KEYCLOAK_CLIENT_ID)} style={{ color: '#0284c7', fontWeight: 600 }}>Forgot Password?</a></p>
      <p style={{ marginTop: 28, textAlign: 'center' }}>
        New to Shopnoltd? <a href="/register" style={{ color: '#0284c7' }}>Create an account</a>
      </p>
    </main>
  )
}
