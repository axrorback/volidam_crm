/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const proxy = {
  '/api': 'http://localhost:8000',
  '/media': 'http://localhost:8000',
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5174, proxy },
  preview: { port: 4174, proxy },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
  },
})
