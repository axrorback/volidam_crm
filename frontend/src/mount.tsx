import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'

import { createQueryClient } from './api/queries'
import { ToastProvider } from './components/Toast'
import './index.css'
import { startTelegram } from './lib/telegram'

export function mount(app: ReactNode, basename = '/') {
  startTelegram()
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <QueryClientProvider client={createQueryClient()}>
        <ToastProvider>
          <BrowserRouter basename={basename}>{app}</BrowserRouter>
        </ToastProvider>
      </QueryClientProvider>
    </StrictMode>,
  )
}
