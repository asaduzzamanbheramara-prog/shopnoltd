import React from 'react'

export default class ChunkLoadErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null, retrying: false }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('Shopnoltd page module failed to load:', error, info)
  }

  retry = async () => {
    this.setState({ retrying: true })
    try {
      if ('serviceWorker' in navigator) {
        const registrations = await navigator.serviceWorker.getRegistrations()
        await Promise.allSettled(registrations.map(registration => registration.unregister()))
      }
      if ('caches' in window) {
        const keys = await caches.keys()
        await Promise.allSettled(keys.map(key => caches.delete(key)))
      }
    } catch (error) {
      console.warn('Could not clear the local application cache:', error)
    } finally {
      window.location.reload()
    }
  }

  render() {
    if (!this.state.error) return this.props.children

    return (
      <main role="alert" aria-live="assertive" style={{
        boxSizing: 'border-box',
        maxWidth: 760,
        margin: '48px auto',
        padding: '28px',
        color: '#172033',
        background: '#fff',
        border: '1px solid #dbe3ee',
        borderRadius: 16,
        boxShadow: '0 12px 36px rgba(15, 23, 42, .08)',
        fontFamily: 'system-ui, sans-serif',
      }}>
        <p style={{ margin: '0 0 8px', color: '#b42318', fontWeight: 700 }}>Shopnoltd could not load this page</p>
        <h1 style={{ margin: '0 0 12px', fontSize: 24 }}>A page component failed to download.</h1>
        <p style={{ color: '#475569', lineHeight: 1.6 }}>
          The page files may be out of sync with the current deployment or held in your browser cache.
          Retry clears this site's local cached app files and reloads the latest version. Your Shopnoltd account data is not changed.
        </p>
        <button type="button" disabled={this.state.retrying} onClick={this.retry} style={{
          marginTop: 12,
          padding: '11px 18px',
          border: 0,
          borderRadius: 8,
          background: '#075de7',
          color: '#fff',
          font: 'inherit',
          fontWeight: 650,
          cursor: this.state.retrying ? 'wait' : 'pointer',
        }}>{this.state.retrying ? 'Refreshing Shopnoltd…' : 'Clear app cache and retry'}</button>
        <details style={{ marginTop: 18, color: '#64748b' }}>
          <summary>Technical details</summary>
          <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{String(this.state.error?.message || this.state.error)}</pre>
        </details>
      </main>
    )
  }
}
