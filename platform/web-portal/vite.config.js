import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { normalizeApiOrigin } from './scripts/api-origin.mjs'

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const configuredApi = env.VITE_API_BASE || env.VITE_API_BASE_URL || env.VITE_API_URL || env.VITE_PLATFORM_API_URL || ''
  // A production bundle must never be emitted with an implicit PC-1 or legacy API target.
  const apiOrigin = normalizeApiOrigin(configuredApi, {
    required: command === 'build' && mode === 'production',
  })

  return {
    plugins: [react({ jsxRuntime: 'automatic' })],
    server: {
      host: '0.0.0.0',
      // Local API proxy is enabled only when an explicit, validated API origin is supplied.
      ...(apiOrigin ? { proxy: { '/api': { target: apiOrigin, changeOrigin: true, secure: true } } } : {}),
    },
  }
})
