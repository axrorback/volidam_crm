import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

import { errorText } from '../lib/errors'
import { haptic } from '../lib/telegram'

const ToastContext = createContext<(text: string) => void>(() => {})

const VISIBLE_MS = 4_000

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ text: string } | null>(null)
  const show = useCallback((text: string) => setToast({ text }), [])
  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), VISIBLE_MS)
    return () => clearTimeout(timer)
  }, [toast])
  return (
    <ToastContext value={show}>
      {children}
      <div role="status" className="pointer-events-none fixed inset-x-4 top-4 z-50 mx-auto max-w-md">
        {toast && <p className="rounded-2xl bg-ink p-3.5 text-[15px] text-page shadow-lg">{toast.text}</p>}
      </div>
    </ToastContext>
  )
}

// oxlint-disable-next-line react/only-export-components
export const useToast = () => useContext(ToastContext)

// oxlint-disable-next-line react/only-export-components
export function useToastError() {
  const show = useToast()
  return useCallback((error: unknown) => {
    haptic('error')
    show(errorText(error))
  }, [show])
}
