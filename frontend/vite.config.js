import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": { target: process.env.PAYSPLIT_DEV_API || "https://paysplit-backend-a8ap.onrender.com", changeOrigin: true, rewrite: path => path.slice(4) } } },
})
