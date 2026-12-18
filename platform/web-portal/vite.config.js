import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [
    react({
      jsxRuntime: 'automatic',
    }),
  ],

  server: {
    host: '0.0.0.0',

    proxy: {
      '/api': {
        target: 'https://shopnoltd.onrender.com',
        changeOrigin: true,
        secure: false,
      },
    },
  },
})
