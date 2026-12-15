import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { platformApi } from '../lib/platformApi'
import { AdsterraResponsiveBanner } from '../components/AdsterraAds'
import { useLocale, translate, formatDateTime } from '../lib/i18n'

const shell = { width: '100%', maxWidth: 1000, minWidth: 0, boxSizing: 'border-box', margin: '0 auto', padding: '32px clamp(12px,4vw,16px) 80px', overflowWrap: 'anywhere', fontFamily: 'system-ui, sans-serif' }
const card = { minWidth: 0, boxSizing: 'border-box', background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, padding: 18, marginBottom: 14, overflowWrap: 'anywhere' }

export default function Discover() {
  const locale = useLocale()
  const [posts, setPosts] = useState([])
  const [works, setWorks] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([platformApi.globalFeed(), platformApi.works('open')])
      .then(([feed, openWorks]) => {
        setPosts(Array.isArray(feed) ? feed.slice(0, 8) : (feed?.items || []).slice(0, 8))
        setWorks(Array.isArray(openWorks) ? openWorks.slice(0, 8) : [])
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  return <main style={shell}>
    <header style={{ marginBottom: 24 }}>
      <h1 style={{ marginBottom: 6 }}>{translate('Discover', locale)}</h1>
      <p style={{ color: '#64748b' }}>{translate('Explore public Shopnoltd activity, useful work and new opportunities.', locale)}</p>
    </header>
    {loading && <p>{translate('Loading discovery…', locale)}</p>}
    {error && <p style={{ color: '#b91c1c' }}>{error}</p>}
    <section>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}><h2>{translate('Community', locale)}</h2><Link to="/feed">{translate('Open Feed', locale)} →</Link></div>
      {posts.length === 0 ? <div style={card}>{translate('No public posts yet.', locale)}</div> : posts.map(post => <article key={post.id} style={card}><b>{post.user_id}</b><p style={{ whiteSpace: 'pre-wrap', lineHeight: 1.6 }}>{post.content}</p><Link to={`/post/${post.id}`}>{translate('Open post', locale)} →</Link></article>)}
    </section>
    {posts.length > 0 && <AdsterraResponsiveBanner />}
    <section>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}><h2>{translate('Open work', locale)}</h2><Link to="/work">{translate('Browse all work', locale)} →</Link></div>
      {works.length === 0 ? <div style={card}>{translate('No open work is currently available.', locale)}</div> : works.map(work => <article key={work.id} style={card}><div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}><b>{work.title}</b><b>{work.reward_amount} {work.currency}</b></div><p>{work.description}</p><small>{work.max_workers} worker slot(s) · {work.deadline ? formatDateTime(work.deadline, locale) : translate('No deadline', locale)}</small></article>)}
    </section>
  </main>
}
