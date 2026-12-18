// Keycloak connection info for the web-portal public client.
 // Override at build time with Vite env vars (VITE_KEYCLOAK_URL etc.).
 // The empty fallback also keeps config importable by Node-based unit tests.
 const env = import.meta.env || {}
 const origin = typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5173'
 export const KEYCLOAK_URL = env.VITE_KEYCLOAK_URL || 'https://auth.shopnoltd.dpdns.org'
 export const KEYCLOAK_REALM = env.VITE_KEYCLOAK_REALM || 'shopnoltd'
 export const KEYCLOAK_CLIENT_ID = env.VITE_KEYCLOAK_CLIENT_ID || 'shopnoltd-web'
 export const REDIRECT_URI = `${origin}/callback`
 export const API_URL = env.VITE_API_URL || ''

 // Keep the known-configured Keycloak social providers visible on preview builds.
 // An explicit "false" can still disable a provider for a deployment.
 // Production and preview use the same configured Keycloak realm/client.
 const socialProviderEnabled = (value) => value !== 'false'
 export const SOCIAL_LOGIN_PROVIDERS = {
   google: socialProviderEnabled(env.VITE_SOCIAL_LOGIN_GOOGLE),
   facebook: socialProviderEnabled(env.VITE_SOCIAL_LOGIN_FACEBOOK),
   github: socialProviderEnabled(env.VITE_SOCIAL_LOGIN_GITHUB),
 }
