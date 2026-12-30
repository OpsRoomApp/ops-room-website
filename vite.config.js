import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
const apiProxy = {
  '/api': {
    target: 'https://opsroom.live',
    changeOrigin: true,
    secure: true,
  },
}

export default defineConfig({
  plugins: [react()],
  // Local preview uses the existing public community API so the Live Map tab
  // behaves like production. Production builds still call the same-origin
  // /api path and nginx proxies it to the local admin API.
  server: { proxy: apiProxy },
  preview: { proxy: apiProxy },
})
