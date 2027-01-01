import React, { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { platformApi } from '../lib/platformApi'

const shell = { maxWidth: 520, margin: '48px auto', padding: '0 16px 64px', fontFamily: 'system-ui, sans-serif' }
const card = { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 16, padding: 24, boxShadow: '0 8px 30px rgba(15,23,42,.06)' }
const field = { display: 'block', width: '100%', boxSizing: 'border-box', padding: '12px 13px', border: '1px solid #cbd5e1', borderRadius: 9, font: 'inherit', marginTop: 7 }
const primary = { width: '100%', padding: '12px 16px', border: 0, borderRadius: 9, background: '#075985', color: '#fff', fontWeight: 700, fontSize: 15, cursor: 'pointer' }

export default function MailActionPage() {
  const location = useLocation()
  const purpose = location.pathname === '/mail/activate' ? 'activation' : 'password_reset'
  const isActivation = purpose === 'activation'
  const [token, setToken] = useState(() => new URLSearchParams(window.location.search).get('token') || '')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  // Remove the one-time secret from browser history/address bar immediately.
  // Keep it only in component memory until the user submits the form.
  useEffect(() => {
    const previousPolicy = document.querySelector('meta[name="referrer"]')
    const meta = document.createElement('meta')
    meta.name = 'referrer'
    meta.content = 'no-referrer'
    document.head.appendChild(meta)
    if (window.location.search) {
      window.history.replaceState(window.history.state, '', window.location.pathname)
    }
    return () => {
      meta.remove()
      if (previousPolicy?.isConnected) document.head.appendChild(previousPolicy)
    }
  }, [])

  const passwordValid = password.length >= 16 && password.length <= 256 && !/[\x00-\x1f\x7f]/.test(password)
  const canSubmit = Boolean(token && passwordValid && password === confirm && !busy && !success)

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (!token) { setError('This link is missing its security token. Request a new email link.'); return }
    if (!passwordValid) { setError('Use a password of 16–256 characters without control characters.'); return }
    if (password !== confirm) { setError('The passwords do not match.'); return }

    setBusy(true)
    try {
      await platformApi.completeMailboxAction(purpose, { token, password })
      setSuccess(true)
      setToken('')
      setPassword('')
      setConfirm('')
    } catch (err) {
      setError(err?.message || 'The request could not be completed. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const title = isActivation ? 'Activate your mailbox' : 'Reset your mailbox password'
  const description = isActivation
    ? 'Choose a secure password to finish setting up your Shopnoltd mailbox.'
    : 'Choose a new secure password for your Shopnoltd mailbox.'

  return <main style={shell}>
    <section style={card}>
      <div style={{ color: '#075985', fontWeight: 800, letterSpacing: '.04em', fontSize: 12, textTransform: 'uppercase' }}>Shopnoltd Mail</div>
      <h1 style={{ margin: '8px 0', fontSize: 27, color: '#0f172a' }}>{success ? (isActivation ? 'Mailbox activated' : 'Password updated') : title}</h1>
      {success ? <>
        <p role="status" style={{ color: '#166534', lineHeight: 1.6 }}>{isActivation ? 'Your mailbox is now active. You can sign in to webmail with your new password.' : 'Your mailbox password has been changed successfully.'}</p>
        <p><a href="https://webmail.shopnoltd.dpdns.org" style={{ color: '#075985', fontWeight: 700 }}>Open Shopnoltd Webmail →</a></p>
        <Link to="/login">Return to Shopnoltd</Link>
      </> : <>
        <p style={{ color: '#475569', lineHeight: 1.6 }}>{description}</p>
        {!token && <p role="alert" style={{ background: '#fff7ed', color: '#9a3412', padding: 12, borderRadius: 9 }}>This link is incomplete or has already been removed. Request a new activation or reset email.</p>}
        <form onSubmit={submit}>
          <label htmlFor="mail-action-password" style={{ display: 'block', marginTop: 18, fontWeight: 650 }}>New password</label>
          <input id="mail-action-password" type={showPassword ? 'text' : 'password'} autoComplete="new-password" minLength={16} maxLength={256} required value={password} onChange={e => setPassword(e.target.value)} style={field} />
          <label htmlFor="mail-action-confirm" style={{ display: 'block', marginTop: 16, fontWeight: 650 }}>Confirm new password</label>
          <input id="mail-action-confirm" type={showPassword ? 'text' : 'password'} autoComplete="new-password" minLength={16} maxLength={256} required value={confirm} onChange={e => setConfirm(e.target.value)} style={field} />
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, margin: '12px 0', color: '#475569', fontSize: 14 }}>
            <input type="checkbox" checked={showPassword} onChange={e => setShowPassword(e.target.checked)} /> Show password
          </label>
          <p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.5 }}>Use 16–256 characters. Avoid reusing passwords from other websites. Your password is sent securely to Shopnoltd Mail and is never displayed in the response.</p>
          {error && <p role="alert" style={{ background: '#fff7ed', color: '#9a3412', padding: 12, borderRadius: 9 }}>{error}</p>}
          <button type="submit" disabled={!canSubmit} style={{ ...primary, opacity: canSubmit ? 1 : .55, cursor: canSubmit ? 'pointer' : 'not-allowed' }}>{busy ? 'Securing mailbox…' : (isActivation ? 'Activate mailbox' : 'Update password')}</button>
        </form>
        <p style={{ marginTop: 18, fontSize: 13, color: '#64748b' }}>Having trouble? <Link to="/contact">Contact Shopnoltd Support</Link>.</p>
      </>}
    </section>
  </main>
}
