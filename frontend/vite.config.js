import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Forward API calls to the Python backend (python backend/app.py).
    // 127.0.0.1 instead of localhost: on Windows, Node can resolve "localhost" to
    // the IPv6 address ::1, but Flask only listens on 127.0.0.1 (IPv4).
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
