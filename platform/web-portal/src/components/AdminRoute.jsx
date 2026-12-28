import { Navigate, useLocation } from 'react-router-dom'
import { isPlatformAdmin, isTenantOwner } from '../lib/jwt'

export default function AdminRoute({ children, allowTenantOwner = false }) {
  const location = useLocation()
  const token = localStorage.getItem('shopno_token')

  // Not authenticated.
  if (!token) {
    const next = `${location.pathname}${location.search}${location.hash}`
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />
  }

  // Platform administration stays platform_admin-only. Individual tenant
  // management pages may explicitly opt in to the canonical tenant_owner role.
  if (!isPlatformAdmin() && !(allowTenantOwner && isTenantOwner())) {
    return <Navigate to="/dashboard" replace />
  }

  return children
}
