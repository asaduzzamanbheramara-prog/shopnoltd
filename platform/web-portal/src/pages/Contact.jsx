import React, { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useLocale, translate } from '../lib/i18n'

const SUPPORT_EMAIL = 'support@shopnoltd.dpdns.org'

export default function Contact() {
  const locale = useLocale()
  const [form, setForm] = useState({ name: '', email: '', message: '' })
  const [notice, setNotice] = useState('')

  const mailto = useMemo(() => {
    const subject = form.name ? `Shopnoltd support request from ${form.name}` : 'Shopnoltd support request'
    const body = [
      form.message,
      '',
      `Name: ${form.name || '(not provided)'}`,
      `Reply email: ${form.email || '(not provided)'}`,
    ].join('\\n')
    return `mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`
  }, [form])

  function update(field, value) {
    setForm(current => ({ ...current, [field]: value }))
    setNotice('')
  }

  function compose(e) {
    e.preventDefault()
    setNotice(translate('Your email application should open with the support request ready to review. Send it to contact Shopnoltd.', locale))
    window.location.href = mailto
  }

  return <main style={{ maxWidth: 900, margin: '0 auto', padding: '48px 20px 80px', lineHeight: 1.7, color: '#172033', fontFamily: 'system-ui,sans-serif' }}>
    <header style={{ marginBottom: 32 }}>
      <div style={{ color: '#0284c7', fontWeight: 800 }}>{translate('Shopnoltd', locale)}</div>
      <h1 style={{ fontSize: 'clamp(34px,6vw,52px)', lineHeight: 1.1, margin: '12px 0' }}>{translate('Contact Shopnoltd', locale)}</h1>
      <p style={{ color: '#475569', fontSize: 18 }}>{translate('For account, privacy, service, or general website questions, use the support request composer below.', locale)}</p>
    </header>

    <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(260px,1fr))', gap: 18 }}>
      <form onSubmit={compose} style={{ padding: 24, border: '1px solid #e2e8f0', borderRadius: 16, display: 'grid', gap: 12 }}>
        <h2 style={{ marginTop: 0 }}>{translate('Compose a support request', locale)}</h2>
        <label style={{ display: 'grid', gap: 4 }}>{translate('Name', locale)} <span aria-hidden="true" style={{ color: '#b91c1c' }}>*</span><input required minLength={2} maxLength={80} placeholder={translate('Your full name', locale)} aria-describedby="contact-name-help" value={form.name} onChange={e => update('name', e.target.value)} autoComplete="name" style={{ minHeight: 42, padding: '0 10px', border: '1px solid #cbd5e1', borderRadius: 8, font: 'inherit' }} /></label>
        <small id="contact-name-help" style={{ color: '#64748b' }}>{translate('Required. Enter at least 2 characters.', locale)}</small>
        <label style={{ display: 'grid', gap: 4 }}>{translate('Reply email', locale)} <span aria-hidden="true" style={{ color: '#b91c1c' }}>*</span><input required type="email" maxLength={254} placeholder="you@example.com" aria-describedby="contact-email-help" value={form.email} onChange={e => update('email', e.target.value)} autoComplete="email" style={{ minHeight: 42, padding: '0 10px', border: '1px solid #cbd5e1', borderRadius: 8, font: 'inherit' }} /></label>
        <small id="contact-email-help" style={{ color: '#64748b' }}>{translate('Required. Use an email address where we can reply.', locale)}</small>
        <label style={{ display: 'grid', gap: 4 }}>{translate('Message', locale)} <span aria-hidden="true" style={{ color: '#b91c1c' }}>*</span><textarea required minLength={10} maxLength={5000} placeholder={translate('How can we help? (at least 10 characters)', locale)} aria-describedby="contact-message-help" value={form.message} onChange={e => update('message', e.target.value)} rows={6} style={{ padding: 10, border: '1px solid #cbd5e1', borderRadius: 8, font: 'inherit', resize: 'vertical' }} /></label>
        <small id="contact-message-help" style={{ color: '#64748b' }}>{translate('Required. 10–5,000 characters. Do not include passwords or payment secrets.', locale)}</small>
        <button type="submit" style={{ minHeight: 46, border: 0, borderRadius: 9, padding: '0 18px', background: '#0284c7', color: 'white', fontWeight: 700, fontSize: 16, cursor: 'pointer' }}>{translate('Open email draft', locale)}</button>
        {notice && <p role="status" aria-live="polite" style={{ marginBottom: 0, color: '#166534' }}>{notice}</p>}
      </form>

      <article style={{ padding: 24, border: '1px solid #e2e8f0', borderRadius: 16 }}>
        <h2 style={{ marginTop: 0 }}>{translate('Email support', locale)}</h2>
        <p>{translate('Messages are sent through your own email application; Shopnoltd does not claim a ticket was created until the email is actually sent.', locale)}</p>
        <p><a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a></p>
        <p style={{ color: '#64748b' }}>{translate('Please do not include passwords, payment credentials, API keys, or authentication tokens.', locale)}</p>
      </article>
    </section>

    <section style={{ marginTop: 32 }}><h2>{translate('Useful pages', locale)}</h2><p><Link to="/about">{translate('About Shopnoltd', locale)}</Link> · <Link to="/services">{translate('Services', locale)}</Link> · <Link to="/blog">{translate('Blog', locale)}</Link> · <Link to="/privacy">{translate('Privacy Policy', locale)}</Link> · <Link to="/terms">{translate('Terms of Service', locale)}</Link></p></section>
  </main>
}
