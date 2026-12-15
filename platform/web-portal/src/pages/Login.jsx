import { useState } from 'react'
import { useLocale, translate } from '../lib/i18n'
import { KEYCLOAK_CLIENT_ID, KEYCLOAK_REALM, KEYCLOAK_URL, REDIRECT_URI, SOCIAL_LOGIN_PROVIDERS } from '../config'
import { randomString, codeChallengeFor } from '../pkce'
import { clearAuthSession } from '../lib/authSession'

const PROVIDERS = [
  { id: 'google', label: 'Continue with Google', icon: 'G' },
  { id: 'facebook', label: 'Continue with Facebook', icon: 'f' },
  { id: 'github', label: 'Continue with GitHub', icon: 'GH' },
].filter((provider) => SOCIAL_LOGIN_PROVIDERS[provider.id])

async function startLogin(provider = '', forceLogin = false) {
  clearAuthSession(localStorage, sessionStorage)
  sessionStorage.setItem('shopno_auth_intent', 'login')
  sessionStorage.setItem('shopno_auth_method', provider || 'shopnoltd')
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
  })

  if (forceLogin) params.set('prompt', 'login')
  if (provider) params.set('kc_idp_hint', provider)

  window.location.assign(
    `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect/auth?${params.toString()}`
  )
}

export default function Login() {
  const locale = useLocale()
  const [error, setError] = useState('')
  const continueLogin = (provider = '', forceLogin = false) => {
    startLogin(provider, forceLogin).catch((err) => {
      setError(err?.message || translate('Unable to start secure sign-in. Please try again.', locale))
    })
  }

  return (
    <main style={{ maxWidth: 520, width: '100%', margin: 'clamp(28px, 8vw, 60px) auto', padding: 'clamp(20px, 5vw, 32px)', fontFamily: 'system-ui, sans-serif', boxSizing: 'border-box' }}>
      <h1>{translate('Sign in to Shopnoltd', locale)}</h1>
      <p style={{ color: '#64748b' }}>{translate('Choose how you want to sign in.', locale)}</p>
      {error && <p role='alert' style={{ color: '#b91c1c' }}>{error}</p>}
      <button onClick={() => continueLogin()} style={{ width: '100%', padding: 14, marginTop: 18, border: 0, borderRadius: 8, background: '#0ea5e9', color: 'white', fontSize: 16, cursor: 'pointer' }}>
        {translate('Continue with Shopnoltd', locale)}
      </button>
      {PROVIDERS.length > 0 && <>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, margin: '24px 0', color: '#94a3b8' }}>
        <div style={{ flex: 1, height: 1, background: '#e2e8f0' }} /> OR <div style={{ flex: 1, height: 1, background: '#e2e8f0' }} />
      </div>
      <div style={{ display: 'grid', gap: 10 }}>
        {PROVIDERS.map((provider) => (
          <button key={provider.id} onClick={() => continueLogin(provider.id, true)} style={{ width: '100%', padding: 13, border: '1px solid #cbd5e1', borderRadius: 8, background: 'white', color: '#0f172a', fontSize: 15, cursor: 'pointer' }}>
            <strong style={{ marginRight: 8 }}>{provider.icon}</strong>{translate(provider.label, locale)}
          </button>
        ))}
      </div>
      </>}
      <p style={{ marginTop: 18, textAlign: 'center' }}><a href={KEYCLOAK_URL.replace(/\/$/, '') + '/realms/' + encodeURIComponent(KEYCLOAK_REALM) + '/login-actions/reset-credentials?client_id=' + encodeURIComponent(KEYCLOAK_CLIENT_ID)} style={{ color: '#0284c7', fontWeight: 600 }}>{translate('Forgot Password?', locale)}</a></p>
      <p style={{ marginTop: 28, textAlign: 'center' }}>
        {translate('New to Shopnoltd?', locale)} <a href="/register" style={{ color: '#0284c7' }}>{translate('Create an account', locale)}</a>
      </p>
    </main>
  )
}
