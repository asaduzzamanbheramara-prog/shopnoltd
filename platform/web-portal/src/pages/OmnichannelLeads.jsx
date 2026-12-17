import { useEffect, useState } from 'react'
import { platformApi } from '../lib/platformApi'

const STATUSES = ['new', 'reviewed', 'contacted', 'replied', 'qualified', 'quoted', 'won', 'lost']
const CATEGORIES = [
  ['interior_design', 'Interior Design & Decoration'],
  ['data_management', 'Data Management'],
  ['software_services', 'Software Services'],
  ['other', 'Other'],
]

const initialForm = {
  lead_name: '', contact_email: '', contact_phone: '', service_category: 'interior_design',
  source_url: '', source_platform: '', evidence_summary: '', notes: '',
  source_attestation: false, contact_permission: false,
}

export default function OmnichannelLeads() {
  const [leads, setLeads] = useState([])
  const [form, setForm] = useState(initialForm)
  const [filter, setFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [busyId, setBusyId] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      setLeads(await platformApi.omnichannelLeads(filter, 100))
    } catch (err) {
      setError(err.message || 'Unable to load leads')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [filter])

  function changeForm(event) {
    const { name, value, checked, type } = event.target
    setForm(current => ({ ...current, [name]: type === 'checkbox' ? checked : value }))
  }

  async function submit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')
    try {
      await platformApi.createOmnichannelLead({
        ...form,
        contact_email: form.contact_email || null,
        contact_phone: form.contact_phone || null,
        source_url: form.source_url || null,
        source_platform: form.source_platform || null,
        evidence_summary: form.evidence_summary || null,
        notes: form.notes || null,
      })
      setForm(initialForm)
      setNotice('Lead saved. No message was sent.')
      await load()
    } catch (err) {
      setError(err.message || 'Unable to save lead')
    } finally {
      setSaving(false)
    }
  }

  async function updateStatus(lead, status) {
    setBusyId(lead.id)
    setError('')
    try {
      await platformApi.updateOmnichannelLead(lead.id, { status })
      await load()
    } catch (err) {
      setError(err.message || 'Unable to update lead')
    } finally {
      setBusyId('')
    }
  }

  return (
    <main style={{ maxWidth: 1100, margin: '0 auto', padding: 24 }}>
      <h1>Omnichannel Lead CRM</h1>
      <p>Manually add a lead from a public post or a source shared with permission. Shopnoltd stores the source and evidence; it does not fetch the URL, scrape social networks, or contact the lead automatically.</p>
      {error && <p role="alert" style={{ color: '#b42318' }}>{error}</p>}
      {notice && <p role="status" style={{ color: '#067647' }}>{notice}</p>}

      <section aria-labelledby="lead-create-heading" style={{ border: '1px solid #cbd5e1', borderRadius: 12, padding: 18, margin: '20px 0' }}>
        <h2 id="lead-create-heading">Add lead</h2>
        <form onSubmit={submit} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 12 }}>
          <label>Lead / contact name *
            <input name="lead_name" required maxLength={200} value={form.lead_name} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }} />
          </label>
          <label>Service category *
            <select name="service_category" value={form.service_category} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }}>
              {CATEGORIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label>Email (optional)
            <input type="email" name="contact_email" maxLength={320} value={form.contact_email} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }} />
          </label>
          <label>Phone (optional)
            <input name="contact_phone" maxLength={64} value={form.contact_phone} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }} />
          </label>
          <label>Source platform
            <input name="source_platform" maxLength={40} placeholder="Facebook, LinkedIn, website…" value={form.source_platform} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }} />
          </label>
          <label>Public source URL
            <input type="url" name="source_url" maxLength={2048} placeholder="https://…" value={form.source_url} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }} />
          </label>
          <label style={{ gridColumn: '1 / -1' }}>Evidence summary
            <textarea name="evidence_summary" maxLength={2000} rows={2} value={form.evidence_summary} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }} />
          </label>
          <label style={{ gridColumn: '1 / -1' }}>Internal notes
            <textarea name="notes" maxLength={4000} rows={2} value={form.notes} onChange={changeForm} style={{ display: 'block', width: '100%', padding: 9 }} />
          </label>
          <label style={{ gridColumn: '1 / -1', display: 'flex', gap: 9, alignItems: 'flex-start' }}>
            <input type="checkbox" name="source_attestation" checked={form.source_attestation} onChange={changeForm} required />
            I confirm this is a public source or was submitted/shared with permission.
          </label>
          <label style={{ gridColumn: '1 / -1', display: 'flex', gap: 9, alignItems: 'flex-start' }}>
            <input type="checkbox" name="contact_permission" checked={form.contact_permission} onChange={changeForm} />
            I have a valid basis / permission to contact this person about the requested service.
          </label>
          <div style={{ gridColumn: '1 / -1' }}>
            <button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save lead'}</button>
          </div>
        </form>
      </section>

      <section aria-labelledby="lead-list-heading">
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <h2 id="lead-list-heading" style={{ marginRight: 'auto' }}>Lead pipeline</h2>
          <label htmlFor="lead-status-filter">Filter </label>
          <select id="lead-status-filter" value={filter} onChange={event => setFilter(event.target.value)} style={{ padding: 9 }}>
            <option value="">All statuses</option>
            {STATUSES.map(status => <option key={status} value={status}>{status}</option>)}
          </select>
          <button type="button" onClick={load} disabled={loading}>Refresh</button>
        </div>
        {loading ? <p>Loading leads…</p> : leads.length === 0 ? <p>No leads in this view yet.</p> : (
          <div style={{ display: 'grid', gap: 12 }}>
            {leads.map(lead => (
              <article key={lead.id} style={{ border: '1px solid #cbd5e1', borderRadius: 12, padding: 16 }}>
                <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
                  <h3 style={{ margin: 0, flex: 1 }}>{lead.lead_name}</h3>
                  <label>Status
                    <select aria-label={'Status for ' + lead.lead_name} value={lead.status} disabled={busyId === lead.id} onChange={event => updateStatus(lead, event.target.value)} style={{ marginLeft: 8, padding: 7 }}>
                      {STATUSES.map(status => <option key={status} value={status}>{status}</option>)}
                    </select>
                  </label>
                </div>
                <p>{CATEGORIES.find(([value]) => value === lead.service_category)?.[1] || lead.service_category}</p>
                {lead.contact_email && <p>Email: {lead.contact_email}</p>}
                {lead.contact_phone && <p>Phone: {lead.contact_phone}</p>}
                {lead.source_url && <p>Source: <a href={lead.source_url} target="_blank" rel="noopener noreferrer">Open submitted source</a></p>}
                {lead.evidence_summary && <p>{lead.evidence_summary}</p>}
                {lead.notes && <p style={{ whiteSpace: 'pre-wrap' }}>Notes: {lead.notes}</p>}
                <small>Contact permission: {lead.contact_permission ? 'confirmed by submitter' : 'not confirmed — do not contact'}</small>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  )
}
