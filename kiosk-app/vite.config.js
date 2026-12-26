import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// the pickup station (pickup.html) is its own screen beside the locker wall; /pickup opens it
const pickupRoute = {
  name: 'pickup-route',
  configureServer(server) {
    server.middlewares.use((req, _res, next) => {
      if (/^\/pickup\/?(\?|$)/.test(req.url)) req.url = req.url.replace(/^\/pickup\/?/, '/pickup.html')
      next()
    })
  },
}

// VITE_BACKEND (in the environment or .env.local) says where the shared base is
const env = loadEnv('development', '.', 'VITE_')

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), pickupRoute],
  build: {
    // two screens: the ordering kiosk (index.html) and the pickup station (pickup.html)
    rollupOptions: {
      input: { main: 'index.html', pickup: 'pickup.html' },
    },
  },
  server: {
    // forward API calls (/api/v1/...) to the shared base, which serves /v1/..., so the browser sees one origin
    proxy: {
      '/api': {
        target: env.VITE_BACKEND || 'http://localhost:8097',
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
