import React, { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { platformApi } from '../lib/platformApi'
import { AdsterraResponsiveBanner } from '../components/AdsterraAds'
import TrafficPublisherPlacement from '../components/TrafficPublisherPlacement'
import BlogFeedCard from '../components/BlogFeedCard'

const shell = { width: '100%', maxWidth: 900, minWidth: 0, boxSizing: 'border-box', margin: '0 auto', padding: '28px clamp(12px,4vw,16px) 80px', overflowWrap: 'anywhere', fontFamily: 'system-ui, sans-serif' }
const card = { minWidth: 0, boxSizing: 'border-box', background: '#fff', border: '1px solid #e2e8f0', borderRadius: 14, padding: 18, marginBottom: 14, overflowWrap: 'anywhere' }

function normalizeMedia(value) {
  if (Array.isArray(value)) return value
  if (typeof value === 'string') {
    try {
      const parsed = JSON.parse(value)
      return Array.isArray(parsed) ? parsed : []
    } catch { return [] }
  }
  return []
}

function PostCard({ post, refresh, following, toggleFollow }) {
  const navigate = useNavigate()
  const [liked, setLiked] = useState(false)
  const [saved, setSaved] = useState(false)
  const [comments, setComments] = useState([])
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const commentInputRef = useRef(null)
  const isFollowing = following.has(String(post.user_id))
  const mediaItems = normalizeMedia(post.media).map((item) => {
    const url = typeof item === 'string' ? item : (item?.url || item?.src || '')
    return { url, type: typeof item === 'object' ? item?.type : '' }
  }).filter(item => /^https?:\/\//i.test(item.url))

  useEffect(() => {
    platformApi.view(post.id).catch(() => {})
    platformApi.isLiked(post.id).then((result) => setLiked(Boolean(result?.liked))).catch(() => {})
    platformApi.isSaved(post.id).then((result) => setSaved(Boolean(result?.saved))).catch(() => {})
    platformApi.comments(post.id).then(setComments).catch(() => {})
  }, [post.id])

  async function toggleLike() {
    setBusy(true)
    try {
      const data = liked ? await platformApi.unlike(post.id) : await platformApi.like(post.id)
      setLiked(!liked)
      refresh(post.id, data?.like_count)
    } catch (e) { alert(e.message) } finally { setBusy(false) }
  }

  async function toggleSave() {
    setBusy(true)
    try {
      const result = saved ? await platformApi.unsavePost(post.id) : await platformApi.savePost(post.id)
      setSaved(Boolean(result?.saved))
    } catch (e) { alert(e.message) } finally { setBusy(false) }
  }

  async function doShare() {
    const url = `${window.location.origin}/post/${post.id}`
    try {
      if (navigator.share) {
        await navigator.share({ title: 'Shopnoltd post', text: post.content?.slice(0, 180) || '', url })
        const result = await platformApi.share(post.id, 'copy')
        refresh(post.id, undefined, undefined, result?.share_count)
        return
      }
      if (!navigator.clipboard?.writeText) throw new Error('Sharing is not available in this browser')
      await navigator.clipboard.writeText(url)
      const result = await platformApi.share(post.id, 'copy')
      refresh(post.id, undefined, undefined, result?.share_count)
      alert('Post link copied.')
    } catch (e) {
      if (e?.name !== 'AbortError') alert(e.message || 'Unable to share this post.')
    }
  }

  async function addComment(e) {
    e.preventDefault()
    if (!comment.trim()) return
    try {
      await platformApi.comment(post.id, comment.trim())
      setComment('')
      setComments(await platformApi.comments(post.id))
      refresh(post.id, undefined, (post.comment_count || 0) + 1)
    } catch (e) { alert(e.message) }
  }

  const direct = `${window.location.origin}/post/${post.id}`
  return (
    <article style={card}>
      <div style={{ color: '#64748b', fontSize: 13, marginBottom: 10, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <b style={{ color: '#0f172a' }}>{post.user_id}</b>
        {String(post.user_id) !== String(localStorage.getItem('shopno_user_id') || '') && (
          <button onClick={() => toggleFollow(post.user_id)} style={{ padding: '3px 8px' }}>{isFollowing ? 'Following' : 'Follow'}</button>
        )}
        · {post.published_at ? new Date(post.published_at).toLocaleString() : ''}
      </div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 16 }}>
        <button disabled={busy} onClick={toggleLike}>{liked ? '♥ Liked' : '♡ Like'} · {post.like_count || 0}</button>
        <button type="button" onClick={() => commentInputRef.current?.focus()}>Comment · {post.comment_count || comments.length}</button>
        <button onClick={doShare}>↗ Share · {post.share_count || 0}</button>
        <button disabled={busy} onClick={toggleSave}>{saved ? '🔖 Saved' : '🔖 Save'}</button>
        <button onClick={() => navigator.clipboard?.writeText(direct)}>🔗 Copy link</button>
        <button onClick={() => navigate(`/post/${post.id}`)}>Open</button>
      </div>
      <div style={{ whiteSpace: 'pre-wrap', lineHeight: 1.6 }}>{post.content}</div>
      {mediaItems.length > 0 && <div style={{ display: 'grid', gap: 10, marginTop: 12 }}>
        {mediaItems.map((item, index) => /video|\.(mp4|webm|ogg)(?:$|\?)/i.test(`${item.type} ${item.url}`)
          ? <video key={item.url + index} src={item.url} controls preload="metadata" style={{ width: '100%', maxHeight: 520, borderRadius: 10, background: '#0f172a' }} />
          : <img key={item.url + index} src={item.url} alt="" loading="lazy" style={{ width: '100%', maxHeight: 520, objectFit: 'contain', borderRadius: 10, background: '#f8fafc' }} />)}
      </div>}

      <form onSubmit={addComment} style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 14 }}>
        <input ref={commentInputRef} value={comment} onChange={e => setComment(e.target.value)} placeholder="Write a comment…" style={{ flex: 1, padding: 9, border: '1px solid #cbd5e1', borderRadius: 8 }} />
        <button type="submit">Comment · {post.comment_count || comments.length}</button>
      </form>
      {comments.length > 0 && <div style={{ marginTop: 12, borderTop: '1px solid #e2e8f0', paddingTop: 10 }}>
        {comments.slice(-5).map(c => <div key={c.id} style={{ padding: '7px 0', fontSize: 14 }}><b>{c.user_id}</b>: {c.body}</div>)}
      </div>}
    </article>
  )
}

export default function SocialFeed() {
  const [posts, setPosts] = useState([])
  const [content, setContent] = useState('')
  const [mediaUrl, setMediaUrl] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [feedNotice, setFeedNotice] = useState('')
  const [following, setFollowing] = useState(new Set())
  const loadInFlight = useRef(false)

  async function load({ silent = false } = {}) {
    if (loadInFlight.current) return
    loadInFlight.current = true
    if (!silent) {
      setLoading(true)
      setError('')
      setFeedNotice('')
    }
    try {
      // Load the public blog independently from authenticated social endpoints.
      // A social API 401/403 must not hide published blog articles from the feed.
      const [feedResult, articlesResult, followedResult] = await Promise.allSettled([
        (async () => {
          try { return await platformApi.globalFeed() }
          catch (globalError) {
            if (!/401|403|404|not authenticated|forbidden|not found/i.test(globalError.message || '')) throw globalError
            return platformApi.feed()
          }
        })(),
        platformApi.blog(),
        platformApi.following(),
      ])
      const feed = feedResult.status === 'fulfilled' ? feedResult.value : []
      const articles = articlesResult.status === 'fulfilled' ? articlesResult.value : []
      const followed = followedResult.status === 'fulfilled' ? followedResult.value : []
      const socialPosts = (Array.isArray(feed) ? feed : (feed?.items || [])).map(item => ({ ...item, feed_kind: 'social' }))
      const blogPosts = (Array.isArray(articles) ? articles : (articles?.items || []))
        .filter(item => item?.slug && (item.status === undefined || item.status === 'published' || item.published === true))
        .map(item => ({ ...item, feed_kind: 'blog' }))
      if (feedResult.status === 'rejected' && articlesResult.status === 'rejected') {
        throw new Error(feedResult.reason?.message || articlesResult.reason?.message || 'Social feed and blog are unavailable.')
      }
      if (feedResult.status === 'rejected') setFeedNotice('Community posts are temporarily unavailable. Published blog articles are still shown below.')
      else if (articlesResult.status === 'rejected') setFeedNotice('Blog articles are temporarily unavailable. Community posts are still shown below.')
      else setFeedNotice('')
      const combined = [...socialPosts, ...blogPosts].sort((a, b) => {
        const aDate = new Date(a.published_at || a.created_at || 0).getTime()
        const bDate = new Date(b.published_at || b.created_at || 0).getTime()
        return bDate - aDate
      })
      setPosts(combined)
      setFollowing(new Set((Array.isArray(followed) ? followed : []).map(String)))
    } catch (e) {
      if (!silent) {
        setPosts([])
        setError(`Feed could not be loaded: ${e.message}`)
      } else {
        console.warn('Background feed refresh failed; keeping the current feed visible.', e)
      }
    } finally {
      loadInFlight.current = false
      if (!silent) setLoading(false)
    }
  }

  useEffect(() => {
    load()
    const refreshWhenVisible = () => {
      if (!document.hidden) load({ silent: true })
    }
    const timer = window.setInterval(refreshWhenVisible, 45000)
    window.addEventListener('focus', refreshWhenVisible)
    document.addEventListener('visibilitychange', refreshWhenVisible)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', refreshWhenVisible)
      document.removeEventListener('visibilitychange', refreshWhenVisible)
    }
  }, [])

  async function create() {
    const text = content.trim()
    const media = mediaUrl.trim()
    if (!text && !media) return
    if (media) {
      try {
        const parsed = new URL(media)
        if (!['https:', 'http:'].includes(parsed.protocol)) throw new Error('Use an http(s) media URL.')
      } catch (e) {
        setError(e.message || 'Enter a valid image or video URL.')
        return
      }
    }
    try {
      await platformApi.createPost(text || ' ', 'public', media ? [media] : [])
      setContent('')
      setMediaUrl('')
      await load()
    } catch (e) { setError(`Post could not be published: ${e.message}`) }
  }

  async function toggleFollow(userId) {
    const key = String(userId)
    try {
      if (following.has(key)) {
        await platformApi.unfollow(userId)
        setFollowing(current => { const next = new Set(current); next.delete(key); return next })
      } else {
        await platformApi.follow(userId)
        setFollowing(current => new Set(current).add(key))
      }
    } catch (e) { setError(e.message) }
  }

  function refresh(id, likeCount, commentCount, shareCount) {
    setPosts(current => current.map(p => p.id === id ? {
      ...p,
      ...(likeCount !== undefined ? { like_count: likeCount } : {}),
      ...(commentCount !== undefined ? { comment_count: commentCount } : {}),
      ...(shareCount !== undefined ? { share_count: shareCount } : {}),
    } : p))
  }

  return <div style={shell}>
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
      <div><h1 style={{ marginBottom: 4 }}>Shopnoltd Feed</h1><p style={{ color: '#64748b', marginTop: 0 }}>Create, watch, like, comment, share and follow. Feed refreshes automatically every 45 seconds.</p></div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <Link to="/saved-posts" style={{ padding: '9px 13px', border: '1px solid #cbd5e1', borderRadius: 8, textDecoration: 'none', color: '#0f172a', fontWeight: 700 }}>🔖 Saved posts</Link>
        <Link to="/work" style={{ padding: '9px 13px', background: '#0ea5e9', color: '#fff', borderRadius: 8, textDecoration: 'none', fontWeight: 700 }}>Find Work</Link>
      </div>
    </div>
    <section style={card}>
      <textarea value={content} onChange={e => setContent(e.target.value)} rows={4} placeholder="What do you want to share?" style={{ width: '100%', boxSizing: 'border-box', padding: 12, borderRadius: 10, border: '1px solid #cbd5e1', resize: 'vertical' }} />
      <input type="url" value={mediaUrl} onChange={e => setMediaUrl(e.target.value)} placeholder="Optional public image/video URL (https://…)" aria-label="Image or video URL" style={{ width: '100%', boxSizing: 'border-box', padding: 10, marginTop: 10, borderRadius: 8, border: '1px solid #cbd5e1' }} />
      <button onClick={create} style={{ marginTop: 10, padding: '9px 15px', border: 0, borderRadius: 8, background: '#0ea5e9', color: '#fff', fontWeight: 700 }}>Publish</button>
    </section>
    <TrafficPublisherPlacement />
    {loading && <p>Loading feed…</p>}
    {error && <div role="alert" style={{ ...card, color: '#b91c1c' }}>{error} <button onClick={load} style={{ marginLeft: 8 }}>Retry</button></div>}
    {feedNotice && <p role="status" style={{ color: '#64748b', fontSize: 13 }}>{feedNotice}</p>}
    {!loading && !error && posts.length === 0 && <div style={card}>No posts yet. Be the first to publish.</div>}
    {posts.map((post, index) => <React.Fragment key={post.feed_kind === 'blog' ? `blog-${post.slug}` : `social-${post.id}`}>
      {post.feed_kind === 'blog'
        ? <BlogFeedCard post={post} />
        : <PostCard post={post} refresh={refresh} following={following} toggleFollow={toggleFollow} />}
      {(index + 1) % 5 === 0 && index < posts.length - 1 && <AdsterraResponsiveBanner />}
    </React.Fragment>)}
  </div>
}
