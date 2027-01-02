import './devShim.js'
import AdminApprovePayment from './pages/AdminApprovePayment'
import DirectPay from './pages/DirectPay'
import PaymentReview from './pages/PaymentReview'
import './desktop-layout.css'
import ChunkLoadErrorBoundary from './components/ChunkLoadErrorBoundary'
import React, { Suspense, lazy, useEffect } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Routes, Route, Link, useNavigate, useLocation } from 'react-router-dom'
const Home = lazy(() => import('./pages/Home'))
const Pricing = lazy(() => import('./pages/Pricing'))
const Privacy = lazy(() => import('./pages/Privacy'))
const About = lazy(() => import('./pages/About'))
const Contact = lazy(() => import('./pages/Contact'))
const Terms = lazy(() => import('./pages/Terms'))
const Login = lazy(() => import('./pages/Login'))
const Register = lazy(() => import('./pages/Register'))
const Callback = lazy(() => import('./pages/Callback'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const AIWorkspace = lazy(() => import('./pages/AIWorkspace'))
const AIConnections = lazy(() => import('./pages/AIConnections'))
const AIModels = lazy(() => import('./pages/AIModels'))
const AppWorkspace = lazy(() => import('./pages/AppWorkspace'))
const TVHome = lazy(() => import('./pages/TVHome'))
const OmnichannelConnections = lazy(() => import('./pages/OmnichannelConnections'))
const PlatformDirectory = lazy(() => import('./pages/PlatformDirectory'))
const AutomationCenter = lazy(() => import('./pages/AutomationCenter'))
const AgentWorkspace = lazy(() => import('./pages/AgentWorkspace'))
import ProtectedRoute from './components/ProtectedRoute'
const Blog = lazy(() => import('./pages/Blog'))
const BlogAdmin = lazy(() => import('./pages/BlogAdmin'))
const MyBlog = lazy(() => import('./pages/MyBlog'))
const BlogPost = lazy(() => import('./pages/BlogPost'))
const SavedArticles = lazy(() => import('./pages/SavedArticles'))
const Plugins = lazy(() => import('./pages/Plugins'))
const Services = lazy(() => import('./pages/Services'))
const Downloads = lazy(() => import('./pages/Downloads'))
const CloudStorage = lazy(() => import('./pages/CloudStorage'))
const Phone = lazy(() => import('./pages/Phone'))
const DomainRegistration = lazy(() => import('./pages/DomainRegistration'))
const VPN = lazy(() => import('./pages/VPN'))
const DomainManagement = lazy(() => import('./pages/DomainManagement'))
const AdminDashboard = lazy(() => import('./pages/AdminDashboard'))
const AdminInfrastructure = lazy(() => import('./pages/AdminInfrastructure'))
const AdminProfileVideos = lazy(() => import('./pages/AdminProfileVideos'))
const PaymentAccountsAdmin = lazy(() => import('./pages/PaymentAccountsAdmin'))
const DatabaseControlPlane = lazy(() => import('./pages/DatabaseControlPlaneFull'))
const TaskRatesAdmin = lazy(() => import('./pages/TaskRatesAdmin'))
const WorkMarketplaceAdmin = lazy(() => import('./pages/WorkMarketplaceAdmin'))
import AdminRoute from './components/AdminRoute'
import SponsoredSlot from './components/SponsoredSlot'
import MonetagPublisherAds from './components/MonetagPublisherAds'
import TrafficLandingBeacon from './components/TrafficLandingBeacon'
const FinancialCenter = lazy(() => import('./pages/FinancialCenter'))
const CheckoutCurrencySafe = lazy(() => import('./pages/CheckoutCurrencySafe'))
const CheckoutComplete = lazy(() => import('./pages/CheckoutComplete'))
const SocialFeed = lazy(() => import('./pages/SocialFeed'))
const SavedPosts = lazy(() => import('./pages/SavedPosts'))
const PostDetail = lazy(() => import('./pages/PostDetail'))
const WorkHub = lazy(() => import('./pages/WorkHub'))
const WorkDetail = lazy(() => import('./pages/WorkHub').then(module => ({ default: module.WorkDetail })))
const ReferralHub = lazy(() => import('./pages/ReferralHub'))
const ReferralAdmin = lazy(() => import('./pages/ReferralAdmin'))
const ServiceOrdersAdmin = lazy(() => import('./pages/ServiceOrdersAdmin'))
const OmnichannelLeads = lazy(() => import('./pages/OmnichannelLeads'))
const AccountHub = lazy(() => import('./pages/AccountHub'))
const Devices = lazy(() => import('./pages/Devices'))
const UniversalConnectionsHub = lazy(() => import('./pages/UniversalConnectionsHub'))
const Discover = lazy(() => import('./pages/Discover'))
const WebsiteBuilder = lazy(() => import('./pages/WebsiteBuilder'))
const Profiles = lazy(() => import('./pages/Profiles'))
const PublicProfiles = lazy(() => import('./pages/PublicProfiles'))
const DataManagementProfile = lazy(() => import('./pages/DataManagementProfile'))
const InteriorBusinessProfile = lazy(() => import('./pages/InteriorBusinessProfile'))
const MyProfessionalProfile = lazy(() => import('./pages/MyProfessionalProfile'))
const ProfessionalProfilePage = lazy(() => import('./pages/ProfessionalProfilePage'))
import { isPlatformAdmin, isTenantOwner } from './lib/jwt'
const AdminAnalytics = lazy(() => import('./pages/AdminAnalytics'))
const AdminGoogleAnalytics = lazy(() => import('./pages/AdminGoogleAnalytics'))
const Affiliate = lazy(() => import('./pages/Affiliate'))
const AffiliateOffers = lazy(() => import('./pages/AffiliateOffers'))
const AdNetwork = lazy(() => import('./pages/AdNetwork'))
const TrafficCampaigns = lazy(() => import('./pages/TrafficCampaigns'))
const TrafficMarketplace = lazy(() => import('./pages/TrafficMarketplace'))
const TrafficPublisher = lazy(() => import('./pages/TrafficPublisher'))
const TrafficCustomerDashboard = lazy(() => import('./pages/TrafficCustomerDashboard'))
const AdvertisingControl = lazy(() => import('./pages/AdvertisingControl'))
const ReleaseReadiness = lazy(() => import('./pages/ReleaseReadiness'))
import { trackPageView } from './lib/analytics'
import ConsentManager from './components/ConsentManager'
import RegionalPreferences from './components/RegionalPreferences'
import { observeDocumentTranslations, translate, useLocale, useRegionalPreferences } from './lib/i18n'
import GoogleTagLoader from './components/GoogleTagLoader'
import GoogleAdSenseLoader from './components/GoogleAdSenseLoader'
import GoogleTagManagerLoader from './components/GoogleTagManagerLoader'
import ProfitOnContentAds from './components/ProfitOnContentAds'
import { KEYCLOAK_CLIENT_ID, KEYCLOAK_REALM, KEYCLOAK_URL } from './config'

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {})
  })
}

function InstallPrompt() {
  const [prompt, setPrompt] = React.useState(null)
  React.useEffect(() => {
    const handler = (event) => {
      event.preventDefault()
      setPrompt(event)
    }
    window.addEventListener('beforeinstallprompt', handler)
    return () => window.removeEventListener('beforeinstallprompt', handler)
  }, [])
  if (!prompt) return null
  return <button type="button" onClick={async () => { await prompt.prompt(); setPrompt(null) }} style={{ color: 'white', background: 'rgba(255,255,255,0.14)', border: '1px solid rgba(255,255,255,0.5)', borderRadius: 6, padding: '5px 12px', cursor: 'pointer', whiteSpace: 'nowrap' }}>Install Shopnoltd</button>
}

const PUBLIC_LINKS = [['TV Mode', '/tv'], ['Connect Device', 'https://devices.shopnoltd.dpdns.org/'], ['About', '/about'], ['Services', '/services'], ['Pricing', '/pricing'], ['Advertise', '/ads'], ['Traffic Promotion', '/traffic'], ['Profiles', '/profiles'], ['Interior', '/profile/interior-business'], ['VPN', '/vpn'], ['Create Website', '/create-website'], ['Discover', '/discover'], ['Feed', '/feed'], ['Work', '/work'], ['Automation', '/automation'], ['Blog', '/blog'], ['AI', '/ai'], ['Phone', '/phone'], ['Domains', '/domain-registration'], ['Downloads', '/downloads'], ['Affiliate & Tools', '/affiliate'], ['Offers', '/offers'], ['Android Cloud', 'https://android.shopnoltd.dpdns.org/'], ['Release Review', '/release-readiness'], ['Contact', '/contact']]
const STANDALONE_APP_PATHS = new Set(['/android-cloud'])

function Nav() {
  const locale = useLocale()
  const isFilesHost = window.location.hostname === 'files.shopnoltd.dpdns.org'
  const navigate = useNavigate()
  const location = useLocation()
  const token = localStorage.getItem('shopno_token')
  const loggedIn = !!token
  const isAdmin = loggedIn && isPlatformAdmin()
  const isTenantOwnerUser = loggedIn && isTenantOwner()
  const [isMobile, setIsMobile] = React.useState(() => typeof window !== 'undefined' && window.matchMedia('(max-width: 1360px)').matches)
  const [menuOpen, setMenuOpen] = React.useState(false)

  React.useEffect(() => {
    const media = window.matchMedia('(max-width: 1360px)')
    const update = () => {
      setIsMobile(media.matches)
      if (!media.matches) setMenuOpen(false)
    }
    update()
    media.addEventListener?.('change', update)
    return () => media.removeEventListener?.('change', update)
  }, [])

  React.useEffect(() => { setMenuOpen(false) }, [location.pathname])

  function handleLogout() {
    const idToken = localStorage.getItem('shopno_id_token')
    localStorage.removeItem('shopno_token')
    localStorage.removeItem('shopno_refresh_token')
    localStorage.removeItem('shopno_id_token')
    sessionStorage.removeItem('shopno_profile_provisioned')
    setMenuOpen(false)

    const logoutUrl = new URL(`${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect/logout`)
    logoutUrl.searchParams.set('client_id', KEYCLOAK_CLIENT_ID)
    logoutUrl.searchParams.set('post_logout_redirect_uri', `${window.location.origin}/`)
    if (idToken) logoutUrl.searchParams.set('id_token_hint', idToken)
    window.location.assign(logoutUrl.toString())
  }

  function renderPublicLink(label, path) {
    const style = {
      display: isMobile ? 'block' : 'inline-flex',
      color: 'white',
      textDecoration: 'none',
      padding: isMobile ? '9px 4px' : '6px 2px',
      whiteSpace: 'normal',
      overflowWrap: 'anywhere',
      fontWeight: location.pathname === path ? 700 : 400,
      borderBottom: isMobile ? '1px solid rgba(255,255,255,.18)' : 'none',
    }
    const text = translate(label, locale)
    return /^https:\/\//i.test(path) || STANDALONE_APP_PATHS.has(path)
      ? <a key={path} href={path} style={style} target={/^https:\/\//i.test(path) ? '_blank' : undefined} rel={/^https:\/\//i.test(path) ? 'noopener noreferrer' : undefined}>{text}</a>
      : <Link key={path} to={path} style={style}>{text}</Link>
  }

  if (isFilesHost || location.pathname === '/tv') return null

  return <nav aria-label="Main navigation" style={{
    display: 'flex',
    flexDirection: isMobile ? 'column' : 'row',
    alignItems: isMobile ? 'stretch' : 'center',
    flexWrap: 'nowrap',
    gap: 10,
    padding: '12px clamp(14px, 3vw, 24px)',
    background: '#0ea5e9',
    color: 'white',
    boxSizing: 'border-box',
    width: '100%',
    minWidth: 0,
  }}>
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, minWidth: 0 }}>
      <Link to="/" style={{ color: 'white', display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, fontSize: 20, textDecoration: 'none', whiteSpace: 'nowrap', minWidth: 0 }}>
        <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="Shopnoltd" style={{ height: 28, width: 28, objectFit: 'contain', flexShrink: 0 }} />Shopnoltd
      </Link>
      <RegionalPreferences />
      {isMobile && <button type="button" aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'} aria-expanded={menuOpen} onClick={() => setMenuOpen(open => !open)} style={{ color: 'white', background: 'rgba(255,255,255,.12)', border: '1px solid rgba(255,255,255,.55)', borderRadius: 8, padding: '8px 12px', font: 'inherit', fontWeight: 700, cursor: 'pointer', flexShrink: 0 }}>{menuOpen ? 'Close ✕' : 'Menu ☰'}</button>}
    </div>
    <div style={{
      display: isMobile && !menuOpen ? 'none' : 'flex',
      flexDirection: isMobile ? 'column' : 'row',
      flexWrap: isMobile ? 'nowrap' : 'wrap',
      alignItems: isMobile ? 'stretch' : 'center',
      justifyContent: 'flex-end',
      gap: isMobile ? 2 : '8px 16px',
      minWidth: 0,
      width: isMobile ? '100%' : 'auto',
      ...(isMobile ? { position: 'fixed', top: 64, left: 0, right: 0, bottom: 0, zIndex: 1000, background: '#0ea5e9', padding: '8px 16px 24px', boxSizing: 'border-box', width: 'auto', maxHeight: 'none' } : { maxHeight: 'none' }),
      minHeight: 0,
      ...(isMobile && menuOpen ? { display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', alignContent: 'start' } : {}),
      overflowY: isMobile ? 'auto' : 'visible',
      WebkitOverflowScrolling: isMobile ? 'touch' : 'auto',
      touchAction: isMobile ? 'pan-y' : 'auto',
      overscrollBehaviorY: 'contain',
    }}>
      {PUBLIC_LINKS.map(([label, path]) => renderPublicLink(label, path))}
      <InstallPrompt />
      {!loggedIn && <>
        <Link to="/login" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Login</Link>
        <Link to="/register" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Register</Link>
      </>}
      {loggedIn && <>
        <Link to="/dashboard" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Dashboard</Link>
        <Link to="/traffic/dashboard" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Traffic Dashboard</Link>
        <Link to="/connections" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px', fontWeight: location.pathname.startsWith('/connections') ? 700 : 400 }}>Connections Hub</Link>
        <Link to="/platforms" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Platform Directory</Link>
        <Link to="/create-work" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Create Work</Link>
        <Link to="/my-created-work" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>My Created Work</Link>
        <Link to="/referrals" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Refer & Earn</Link>
        <Link to="/wallet" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Wallet</Link>
        <Link to="/transactions" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Transactions</Link>
        <Link to="/exchange" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Exchange</Link>
        <Link to="/notifications" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Notifications</Link>
        <Link to="/account" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Account</Link>
        <Link to="/devices" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px', fontWeight: location.pathname === '/devices' ? 700 : 400 }}>Connect Device</Link>
        <Link to="/domain-management" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>My Domains</Link>
        <Link to="/my-active-work" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>My Active Works</Link>
        <Link to="/my-submission" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>My Submission</Link>
        <Link to="/work-review" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Work Review</Link>
        <Link to="/my-blog" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>My Blog</Link>
        {isAdmin && <>
          <Link to="/admin" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px', fontWeight: 700 }}>Admin</Link>
          <Link to="/admin/devices" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px', fontWeight: location.pathname === '/admin/devices' ? 700 : 400 }}>Authorized Devices</Link>
          <Link to="/admin/analytics" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Analytics</Link>
          <Link to="/admin/advertising" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px', fontWeight: location.pathname === '/admin/advertising' ? 700 : 400 }}>Advertising Control</Link>
          <Link to="/pay" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Send Money</Link>
          <Link to="/admin/payment-review" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Payment Review</Link>
          <Link to="/admin/payment-accounts" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Payment Accounts</Link>
          <Link to="/admin/database" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Database</Link>
          <Link to="/admin/task-rates" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Task Rates</Link>
          <Link to="/admin/work-marketplace" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Work Marketplace</Link>
          <Link to="/admin/referrals" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Referral Rewards</Link>
          <Link to="/admin/infrastructure" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Infrastructure</Link>
          <Link to="/admin/profile-videos" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Profile Videos</Link>
        </>}
        {(isAdmin || isTenantOwnerUser) && <><Link to="/admin/leads" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Lead CRM</Link><Link to="/admin/service-orders" style={{ color: 'white', textDecoration: 'none', padding: '8px 4px' }}>Service Orders</Link></>}
        <button onClick={handleLogout} style={{ alignSelf: isMobile ? 'flex-start' : 'auto', color: 'white', background: 'transparent', border: '1px solid rgba(255,255,255,0.5)', borderRadius: 6, padding: '8px 12px', cursor: 'pointer' }}>Logout</button>
      </>}
    </div>
  </nav>
}

const SUBDOMAIN_ROUTES = { 'billing.shopnoltd.dpdns.org': '/billing', 'payment.shopnoltd.dpdns.org': '/payments', 'exchange.shopnoltd.dpdns.org': '/exchange', 'admin.shopnoltd.dpdns.org': '/admin', 'support.shopnoltd.dpdns.org': '/dashboard' }
function SubdomainRedirect() { const navigate = useNavigate(); const location = useLocation(); useEffect(() => { const target = SUBDOMAIN_ROUTES[window.location.hostname]; if (target && location.pathname === '/') navigate(target, { replace: true }) }, []); return null }

function TVDeviceRedirect() {
  const navigate = useNavigate()
  const location = useLocation()
  useEffect(() => {
    const ua = navigator.userAgent || ''
    const isTV = /smart[- ]?tv|smarttv|hbbtv|tizen|web0s|webos|netcast|viera|bravia|googletv|google tv|android tv|opera tv|aftb|aftt|fire tv/i.test(ua)
    if (window.location.hostname === 'shopnoltd.dpdns.org' && isTV && location.pathname === '/') navigate('/tv', { replace: true })
  }, [location.pathname, navigate])
  return null
}

function AndroidCloudRedirect() {
  useEffect(() => {
    window.location.replace('https://android.shopnoltd.dpdns.org/')
  }, [])
  return <main role="status" style={{ maxWidth: 720, margin: '80px auto', padding: 24, textAlign: 'center' }}>
    <h1>Opening Android Cloud…</h1>
    <p>Redirecting to the Shopnoltd Android Cloud workspace.</p>
  </main>
}

function OAuthProviderCallback() {
  useEffect(() => {
    window.location.replace(`/api/v1/omnichannel/oauth/callback${window.location.search}`)
  }, [])
  return <main style={{ maxWidth: 720, margin: '80px auto', padding: 24, textAlign: 'center' }}>
    <h1>Finishing provider connection…</h1>
    <p>Please wait while Shopnoltd securely completes the authorization.</p>
  </main>
}

function LocaleDocument() {
  const locale = useLocale()
  const preferences = useRegionalPreferences()
  useEffect(() => {
    document.documentElement.lang = preferences.locale || (locale === 'bn' ? 'bn' : 'en')
    document.documentElement.dir = 'ltr'
    return observeDocumentTranslations(locale)
  }, [locale, preferences.locale])
  return null
}

function AnalyticsTracker() {
  const location = useLocation()
  useEffect(() => { trackPageView(location.pathname + location.search) }, [location.pathname, location.search])
  return null
}

function ProfileProvisioner() {
  const location = useLocation()
  useEffect(() => {
    const token = localStorage.getItem('shopno_token')
    if (!token || sessionStorage.getItem('shopno_profile_provisioned')) return
    const storageApi = import.meta.env.VITE_STORAGE_API_URL || 'https://storage-service.shopnoltd.dpdns.org'
    fetch(storageApi + '/api/v1/profiles/me', {
      headers: { Authorization: 'Bearer ' + token, Accept: 'application/json' },
    }).then(response => {
      if (response.ok) sessionStorage.setItem('shopno_profile_provisioned', '1')
    }).catch(() => {})
  }, [location.pathname])
  return null
}

const ROUTE_METADATA = {
  '/': {
    title: 'Shopnoltd | Digital Services, Domains & Business Tools',
    description: 'Explore Shopnoltd digital services, domain registration, business tools, data collection, communication, and workspace applications.',
  },
  '/about': {
    title: 'About Shopnoltd | Our Platform and Services',
    description: 'Learn about Shopnoltd and its digital platform for domains, business tools, data workflows, communication, and online services.',
  },
  '/services': {
    title: 'Shopnoltd Services | Digital and Business Tools',
    description: 'Explore Shopnoltd services for domain registration, data collection, business applications, communication, and connected platforms.',
  },
  '/pricing': {
    title: 'Shopnoltd Pricing | Plans and Services',
    description: 'Review Shopnoltd service and plan information to find the tools that fit your business and digital workspace needs.',
  },
  '/contact': {
    title: 'Contact Shopnoltd | Support and Inquiries',
    description: 'Contact Shopnoltd for questions about the platform, services, domain registration, and business tools.',
  },
  '/privacy': {
    title: 'Privacy Policy | Shopnoltd',
    description: 'Read how Shopnoltd handles information and privacy when you use its website and digital services.',
  },
  '/terms': {
    title: 'Terms of Service | Shopnoltd',
    description: 'Review the terms and conditions for using the Shopnoltd website and digital services.',
  },
  '/blog': {
    title: 'Shopnoltd Blog | Guides and Updates',
    description: 'Read Shopnoltd guides, practical tips, and platform updates about digital services and business tools.',
  },
  '/profiles': {
    title: 'Shopnoltd Profiles | Professional and Business Profiles',
    description: 'Explore Shopnoltd public professional and business profiles, including data management and interior design services.',
  },
  '/profile/data-management': {
    title: 'Md. Asaduzzaman — Data Management Profile — Shopnoltd',
    description: 'Explore data management, research, statistics, databases, survey systems, ETL, and analysis experience.',
  },
  '/profile/interior-business': {
    title: 'Shopno Interior Design & Decoration — Shopnoltd',
    description: 'Explore residential, corporate, retail, and commercial interior design, renovation, and decoration services.',
  },
  '/plugins': {
    title: 'Shopnoltd Plugins | Integrations and Tools',
    description: 'Explore available Shopnoltd plugins, integrations, and tools for extending your digital workspace.',
  },
  '/downloads': {
    title: 'Shopnoltd Downloads | Official Applications',
    description: 'Find official Shopnoltd applications and downloads for supported devices and operating systems.',
  },
  '/phone': {
    title: 'Shopnoltd Phone | Business Calling and Meetings',
    description: 'Explore Shopnoltd Phone information for business calling, team communication, and meetings.',
  },
  '/domain-registration': {
    title: 'Domain Registration | Shopnoltd',
    description: 'Search for a Shopnoltd subdomain and learn how to register and manage your online address.',
  },
  '/affiliate': {
    title: 'Shopnoltd Affiliate & Tools | Partner Resources',
    description: 'Explore Shopnoltd affiliate information and available tools for partners and users.',
  },
  '/app': {
    title: 'Shopnoltd App Workspace | AI and Code',
    description: 'Open the authenticated Shopnoltd browser workspace for AI and one isolated code-server environment.',
  },
}

function RouteMetadata() {
  const location = useLocation()
  useEffect(() => {
    const path = location.pathname.replace(/\/+$/, '') || '/'
    let metadata = ROUTE_METADATA[path]
    const blogMatch = path.match(/^\/blog\/([^/]+)$/)
    if (!metadata && blogMatch) {
      const articleTitle = blogMatch[1].split('-').filter(Boolean).map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ')
      metadata = {
        title: articleTitle + ' | Shopnoltd Blog',
        description: 'Read this Shopnoltd blog article for practical guides, insights, and platform updates.',
      }
    }

    let description = document.querySelector('meta[name="description"]')
    if (!description) {
      description = document.createElement('meta')
      description.name = 'description'
      document.head.appendChild(description)
    }
    let canonical = document.querySelector('link[rel="canonical"]')

    if (!metadata) {
      if (canonical) canonical.remove()
      document.title = 'Shopnoltd'
      description.content = 'Shopnoltd — All-in-one platform for surveys, chat, meetings, live streaming, cloud storage, and payments.'
      return
    }

    document.title = metadata.title
    description.content = metadata.description
    if (!canonical) {
      canonical = document.createElement('link')
      canonical.rel = 'canonical'
      document.head.appendChild(canonical)
    }
    canonical.href = 'https://shopnoltd.dpdns.org' + (path === '/' ? '/' : path + '/')
  }, [location.pathname])
  return null
}

function App() {
  return <BrowserRouter basename={import.meta.env.BASE_URL}><AnalyticsTracker /><TrafficLandingBeacon /><LocaleDocument /><ProfileProvisioner /><RouteMetadata /><Nav /><SubdomainRedirect /><TVDeviceRedirect /><ProfitOnContentAds /><ConsentManager /><GoogleAdSenseLoader /><GoogleTagLoader /><GoogleTagManagerLoader /><Suspense fallback={<main role="status" style={{ maxWidth: 960, margin: '48px auto', padding: 24, color: '#475569' }}>Loading Shopnoltd…</main>}><Routes>
    <Route path="/" element={window.location.hostname === 'files.shopnoltd.dpdns.org' ? <ProtectedRoute><CloudStorage /></ProtectedRoute> : <Home />} /><Route path="/tv" element={<TVHome />} /><Route path="/cloud-storage" element={<ProtectedRoute><CloudStorage /></ProtectedRoute>} /><Route path="/pricing" element={<Pricing />} /><Route path="/privacy" element={<Privacy />} /><Route path="/about" element={<About />} /><Route path="/contact" element={<Contact />} /><Route path="/terms" element={<Terms />} /><Route path="/create-website" element={<ProtectedRoute><WebsiteBuilder /></ProtectedRoute>} /><Route path="/discover" element={<ProtectedRoute><Discover /></ProtectedRoute>} /><Route path="/feed" element={<ProtectedRoute><SocialFeed /></ProtectedRoute>} /><Route path="/saved-posts" element={<ProtectedRoute><SavedPosts /></ProtectedRoute>} /><Route path="/post/:id" element={<ProtectedRoute><PostDetail /></ProtectedRoute>} />
    <Route path="/work" element={<ProtectedRoute><WorkHub /></ProtectedRoute>} /><Route path="/referrals" element={<ProtectedRoute><ReferralHub /></ProtectedRoute>} /><Route path="/work/:id" element={<ProtectedRoute><WorkDetail /></ProtectedRoute>} /><Route path="/create-work" element={<ProtectedRoute><WorkHub /></ProtectedRoute>} /><Route path="/my-created-work" element={<ProtectedRoute><WorkHub /></ProtectedRoute>} /><Route path="/my-active-work" element={<ProtectedRoute><WorkHub /></ProtectedRoute>} /><Route path="/my-submission" element={<ProtectedRoute><WorkHub /></ProtectedRoute>} /><Route path="/work-review" element={<ProtectedRoute><WorkHub /></ProtectedRoute>} />
    <Route path="/account" element={<ProtectedRoute><AccountHub /></ProtectedRoute>} /><Route path="/devices" element={<ProtectedRoute><Devices /></ProtectedRoute>} /><Route path="/android-cloud" element={<AndroidCloudRedirect />} /><Route path="/admin/devices" element={<AdminRoute><Devices admin /></AdminRoute>} /><Route path="/notifications" element={<ProtectedRoute><AccountHub /></ProtectedRoute>} /><Route path="/my-professional-profile" element={<ProtectedRoute><MyProfessionalProfile /></ProtectedRoute>} />
    <Route path="/profiles" element={<Profiles />} /><Route path="/profile/data-management" element={<DataManagementProfile />} /><Route path="/profile/interior-business" element={<InteriorBusinessProfile />} /><Route path="/profile-view/:slug" element={<ProfessionalProfilePage />} /><Route path="/release-readiness" element={<ReleaseReadiness />} />
    <Route path="/blog" element={<Blog />} /> <Route path="/saved-articles" element={<ProtectedRoute><SavedArticles /></ProtectedRoute>} /><Route path="/ads" element={<ProtectedRoute><AdNetwork /></ProtectedRoute>} /><Route path="/traffic" element={<TrafficMarketplace />} /> <Route path="/traffic/dashboard" element={<ProtectedRoute><TrafficCustomerDashboard /></ProtectedRoute>} /> <Route path="/traffic/publish" element={<ProtectedRoute><TrafficPublisher /></ProtectedRoute>} /><Route path="/traffic/manage" element={<ProtectedRoute><TrafficCampaigns /></ProtectedRoute>} /><Route path="/affiliate" element={<Affiliate />} /><Route path="/offers" element={<AffiliateOffers />} /><Route path="/offers/:slug" element={<AffiliateOffers />} /><Route path="/blog/:slug" element={<BlogPost />} /><Route path="/plugins" element={<Plugins />} /><Route path="/services" element={<Services />} /><Route path="/vpn" element={<ProtectedRoute><VPN /></ProtectedRoute>} /><Route path="/downloads" element={<Downloads />} /><Route path="/phone" element={<Phone />} /><Route path="/domain-registration" element={<DomainRegistration />} />
    <Route path="/login" element={<Login />} /><Route path="/register" element={<Register />} /><Route path="/callback" element={<Callback />} /><Route path="/connections/oauth/callback" element={<OAuthProviderCallback />} /><Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} /><Route path="/connections" element={<ProtectedRoute><UniversalConnectionsHub /></ProtectedRoute>} /><Route path="/connections/platform-accounts" element={<ProtectedRoute><OmnichannelConnections /></ProtectedRoute>} /><Route path="/platforms" element={<ProtectedRoute><PlatformDirectory /></ProtectedRoute>} /><Route path="/automation" element={<ProtectedRoute><AutomationCenter /></ProtectedRoute>} /><Route path="/automation/browser" element={<ProtectedRoute><AgentWorkspace /></ProtectedRoute>} /><Route path="/app" element={<ProtectedRoute><AppWorkspace /></ProtectedRoute>} /><Route path="/ai" element={<ProtectedRoute><AIWorkspace /></ProtectedRoute>} /><Route path="/ai/connections" element={<ProtectedRoute><AIConnections /></ProtectedRoute>} /><Route path="/my-blog" element={<ProtectedRoute><MyBlog /></ProtectedRoute>} /><Route path="/domain-management" element={<ProtectedRoute><DomainManagement /></ProtectedRoute>} />
    <Route path="/billing" element={<ProtectedRoute><FinancialCenter view="billing" /></ProtectedRoute>} /><Route path="/subscriptions" element={<ProtectedRoute><FinancialCenter view="subscriptions" /></ProtectedRoute>} /><Route path="/invoices" element={<ProtectedRoute><FinancialCenter view="invoices" /></ProtectedRoute>} /><Route path="/checkout" element={<ProtectedRoute><CheckoutCurrencySafe /></ProtectedRoute>} /><Route path="/checkout/complete" element={<ProtectedRoute><CheckoutComplete /></ProtectedRoute>} /><Route path="/payments" element={<ProtectedRoute><FinancialCenter view="payments" /></ProtectedRoute>} /><Route path="/transactions" element={<ProtectedRoute><FinancialCenter view="transactions" /></ProtectedRoute>} /><Route path="/wallet" element={<ProtectedRoute><FinancialCenter view="wallet" /></ProtectedRoute>} /><Route path="/wallet/ledger" element={<ProtectedRoute><FinancialCenter view="ledger" /></ProtectedRoute>} /><Route path="/exchange" element={<ProtectedRoute><FinancialCenter view="exchange" /></ProtectedRoute>} /><Route path="/reports" element={<ProtectedRoute><FinancialCenter view="reports" /></ProtectedRoute>} />
    <Route path="/admin" element={<AdminRoute><AdminDashboard /></AdminRoute>} /><Route path="/pay" element={<ProtectedRoute><DirectPay /></ProtectedRoute>} /><Route path="/admin/payment-review" element={<AdminRoute><PaymentReview /></AdminRoute>} /><Route path="/admin/analytics" element={<AdminRoute><AdminAnalytics /></AdminRoute>} /> <Route path="/admin/google-analytics" element={<AdminRoute><AdminGoogleAnalytics /></AdminRoute>} /><Route path="/admin/advertising" element={<AdminRoute><AdvertisingControl /></AdminRoute>} /><Route path="/admin/approve/:txId" element={<AdminRoute><AdminApprovePayment /></AdminRoute>} /><Route path="/admin/payment-accounts" element={<AdminRoute><PaymentAccountsAdmin /></AdminRoute>} />
    <Route path="/admin/leads" element={<AdminRoute allowTenantOwner><OmnichannelLeads /></AdminRoute>} /><Route path="/admin/service-orders" element={<AdminRoute allowTenantOwner><ServiceOrdersAdmin /></AdminRoute>} /><Route path="/admin/database" element={<AdminRoute><DatabaseControlPlane /></AdminRoute>} /><Route path="/admin/task-rates" element={<AdminRoute><TaskRatesAdmin /></AdminRoute>} /><Route path="/admin/work-marketplace" element={<AdminRoute><WorkMarketplaceAdmin /></AdminRoute>} /><Route path="/admin/referrals" element={<AdminRoute><ReferralAdmin /></AdminRoute>} /><Route path="/admin/blog" element={<AdminRoute><BlogAdmin /></AdminRoute>} /><Route path="/admin/infrastructure" element={<AdminRoute><AdminInfrastructure /></AdminRoute>} /><Route path="/admin/profile-videos" element={<AdminRoute><AdminProfileVideos /></AdminRoute>} /><Route path="/admin/ai-models" element={<AdminRoute><AIModels /></AdminRoute>} />
  </Routes></Suspense><SponsoredSlot /><MonetagPublisherAds /></BrowserRouter>
}

ReactDOM.createRoot(document.getElementById('root')).render(<ChunkLoadErrorBoundary><App /></ChunkLoadErrorBoundary>)
import { scheduleTokenRefresh } from './lib/tokenRefresh'
scheduleTokenRefresh()
