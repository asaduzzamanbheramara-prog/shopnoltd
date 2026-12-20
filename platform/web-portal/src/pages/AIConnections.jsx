import { useEffect, useState } from 'react'
import { AlertCircle, ArrowLeft, CheckCircle2, Github, Plus, RefreshCw, Server, Trash2, Zap } from 'lucide-react'
import { Link } from 'react-router-dom'
import { authenticatedRequest } from '../lib/financialApi'

const API = '/api/v1/connections'
async function request(path, options = {}) {
  return authenticatedRequest(API + path, options)
}

const button = { border: '1px solid #d1d5db', borderRadius: 8, padding: '8px 11px', background: '#fff', cursor: 'pointer' }
const input = { width: '100%', boxSizing: 'border-box', padding: 9, border: '1px solid #d1d5db', borderRadius: 8 }

export default function AIConnections() {
  const [items, setItems] = useState([])
  const [kind, setKind] = useState('github')
  const [name, setName] = useState('')
  const [url, setUrl] = useState('')
  const [secret, setSecret] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [results, setResults] = useState({})

  const load = async () => {
    setLoading(true)
    try {
      const payload = await request('')
      if (Array.isArray(payload)) setItems(payload)
      else if (Array.isArray(payload?.items)) setItems(payload.items)
      else throw new Error('The connections service returned an unexpected response.')
      setError('')
    } catch (e) {
      setItems([])
      setError(e.message || 'Unable to load AI connections.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const add = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const created = await request('', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind,
          name,
          base_url: kind === 'local' ? url : null,
          secret: secret || null,
          config: {},
        }),
      })
      setItems((current) => [...current, created])
      setName('')
      setUrl('')
      setSecret('')
    } catch (e) {
      setError(e.message || 'Unable to save this connection.')
    } finally {
      setBusy(false)
    }
  }

  const test = async (id) => {
    setResults((current) => ({ ...current, [id]: { loading: true } }))
    try {
      const result = await request('/' + id + '/test', { method: 'POST' })
      setResults((current) => ({ ...current, [id]: { ...result, loading: false } }))
    } catch (e) {
      setResults((current) => ({
        ...current,
        [id]: { loading: false, error: e.message || 'Connection test failed.' },
      }))
    }
  }

  const remove = async (id) => {
    if (!confirm('Delete this connection?')) return
    try {
      await request('/' + id, { method: 'DELETE' })
      setResults((current) => {
        const next = { ...current }
        delete next[id]
        return next
      })
      await load()
    } catch (e) {
      setError(e.message || 'Unable to delete this connection.')
    }
  }

  const repos = async (id) => {
    setResults((current) => ({ ...current, [id]: { loadingRepos: true } }))
    try {
      const result = await request('/' + id + '/github/repos')
      setResults((current) => ({ ...current, [id]: { repos: result, loadingRepos: false } }))
    } catch (e) {
      setResults((current) => ({
        ...current,
        [id]: { loadingRepos: false, error: e.message || 'Unable to load repositories.' },
      }))
    }
  }

  return (
    <main style={{ maxWidth: 1050, margin: '0 auto', padding: 24 }}>
      <Link to="/ai" style={{ display: 'inline-flex', gap: 6, alignItems: 'center', color: '#374151', textDecoration: 'none', marginBottom: 18 }}>
        <ArrowLeft size={16} /> Back to AI
      </Link>
      <h1 style={{ margin: '0 0 6px' }}>AI Connections</h1>
      <p style={{ margin: '0 0 22px', color: '#6b7280' }}>
        Connect GitHub repositories or an OpenAI-compatible local AI server. Secrets are encrypted server-side.
      </p>

      {error && (
        <div role="alert" style={{ padding: 10, background: '#fef2f2', color: '#991b1b', borderRadius: 8, marginBottom: 14 }}>
          <AlertCircle size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          {error}
          <button type="button" onClick={() => void load()} disabled={loading} style={{ ...button, marginLeft: 10 }}>Retry</button>
        </div>
      )}

      <form onSubmit={add} style={{ border: '1px solid #e5e7eb', borderRadius: 12, padding: 18, marginBottom: 24, display: 'grid', gap: 10 }}>
        <h2 style={{ margin: 0, fontSize: 18 }}>Add connection</h2>
        <select value={kind} onChange={(e) => setKind(e.target.value)} style={input}>
          <option value="github">GitHub</option>
          <option value="local">Local / OpenAI-compatible server</option>
        </select>
        <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Connection name" style={input} />
        {kind === 'local' && <input required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://your-ai-server.example/v1" style={input} />}
        <input required={kind === 'github'} type="password" value={secret} onChange={(e) => setSecret(e.target.value)} placeholder={kind === 'github' ? 'GitHub access token' : 'Optional bearer/API key'} style={input} />
        <button type="submit" disabled={busy} style={{ ...button, background: '#111827', color: '#fff', borderColor: '#111827' }}>
          <Plus size={15} /> {busy ? 'Saving…' : 'Add connection'}
        </button>
      </form>

      <div style={{ display: 'grid', gap: 12 }}>
        {loading && <div role="status" style={{ padding: 25, color: '#6b7280' }}>Loading AI connections…</div>}
        {!loading && items.map((item) => {
          const result = results[item.id] || {}
          return (
            <section key={item.id} style={{ border: '1px solid #e5e7eb', borderRadius: 12, padding: 16 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontWeight: 700 }}>
                  {item.kind === 'github' ? <Github size={18} /> : <Server size={18} />} {item.name}
                </div>
                <button type="button" onClick={() => void remove(item.id)} style={{ ...button, color: '#991b1b' }} aria-label={'Delete ' + item.name}>
                  <Trash2 size={15} />
                </button>
              </div>
              <div style={{ fontSize: 12, color: '#6b7280', marginTop: 5 }}>{item.base_url || 'GitHub API'} · {item.secret_masked || 'No credential'}</div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12 }}>
                <button type="button" onClick={() => void test(item.id)} disabled={result.loading} style={button}>
                  <Zap size={14} /> {result.loading ? 'Testing…' : 'Test'}
                </button>
                {item.kind === 'github' && (
                  <button type="button" onClick={() => void repos(item.id)} disabled={result.loadingRepos} style={button}>
                    <RefreshCw size={14} /> {result.loadingRepos ? 'Loading…' : 'Load repositories'}
                  </button>
                )}
              </div>
              {result.message && (
                <div role="status" style={{ marginTop: 10, padding: 9, borderRadius: 8, background: result.ok ? '#f0fdf4' : '#fef2f2' }}>
                  {result.ok ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />} {result.message}
                </div>
              )}
              {result.repos && (
                <div style={{ marginTop: 10, display: 'grid', gap: 5 }}>
                  {result.repos.map((repo) => (
                    <div key={repo.full_name} style={{ padding: 8, border: '1px solid #eee', borderRadius: 7 }}>
                      {repo.full_name} · {repo.default_branch}
                    </div>
                  ))}
                </div>
              )}
              {result.error && <div role="alert" style={{ marginTop: 10, color: '#991b1b' }}>{result.error}</div>}
            </section>
          )
        })}
        {!loading && !error && !items.length && (
          <div style={{ padding: 25, border: '1px dashed #d1d5db', borderRadius: 10, color: '#6b7280' }}>No connections yet.</div>
        )}
      </div>
    </main>
  )
}
