import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { normalizeApiOrigin } from './scripts/api-origin.mjs'

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // One canonical build-time variable; no legacy aliases or implicit PC-1 defaults.
  const apiOrigin = normalizeApiOrigin(env.VITE_API_BASE, {
    required: command === 'build' && mode === 'production',
  })

  return {
    plugins: [react({ jsxRuntime: 'automatic' })],
    server: {
      host: '0.0.0.0',
      ...(apiOrigin ? { proxy: { '/api': { target: apiOrigin, changeOrigin: true, secure: true } } } : {}),
    },
  }
})
