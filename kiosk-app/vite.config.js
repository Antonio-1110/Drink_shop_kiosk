import { defineConfig } from 'vite'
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
    // forward API calls to the Django dev server so the browser sees one origin
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
