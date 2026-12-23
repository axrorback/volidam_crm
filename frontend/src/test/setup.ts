import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

import { resetSession } from '../api/client'

// jsdom does not implement scrolling. New browsers return a promise here.
window.scrollTo = (() => Promise.resolve()) as unknown as typeof window.scrollTo

afterEach(() => {
  cleanup()
  resetSession()
  vi.unstubAllGlobals()
  delete window.Telegram
})
