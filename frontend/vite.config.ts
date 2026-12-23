/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Connect, type Plugin } from 'vite'

const proxy = {
  '/api': 'http://localhost:8000',
  '/media': 'http://localhost:8000',
  '/ws': { target: 'ws://localhost:8000', ws: true },
}

/** Deep links of the courier app get its own page, as in ./Caddyfile. */
const courierRoutes: Connect.NextHandleFunction = (req, _res, next) => {
  if (/^\/courier\/[^.?]*(\?|$)/.test(req.url ?? '')) req.url = '/courier/index.html'
  next()
}
const courierPages: Plugin = {
  name: 'courier-pages',
  configureServer: (server) => void server.middlewares.use(courierRoutes),
  configurePreviewServer: (server) => void server.middlewares.use(courierRoutes),
}

export default defineConfig({
  plugins: [courierPages, react(), tailwindcss()],
  server: { port: 5174, proxy },
  preview: { port: 4174, proxy },
  // Two Mini Apps in one build: the customer's at / and the courier's at /courier/.
  build: { rolldownOptions: { input: ['index.html', 'courier/index.html'] } },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
  },
})
