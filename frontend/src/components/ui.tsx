import { AlertCircle, LoaderCircle, Minus, Plus } from 'lucide-react'
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'

import { errorText } from '../lib/errors'
import { haptic } from '../lib/telegram'

const VARIANTS = {
  primary: 'bg-water text-on-water',
  soft: 'bg-tint text-ink',
  danger: 'text-bad',
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof VARIANTS; busy?: boolean }

export function Button({ variant = 'primary', busy = false, disabled, className = '', children, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled || busy}
      aria-busy={busy}
      className={`flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl px-5 font-semibold transition active:scale-[.98] disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {busy && <LoaderCircle className="size-5 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function Stepper({ value, max, onChange, label, wide = false }: {
  value: number; max: number; onChange: (value: number) => void; label: string; wide?: boolean
}) {
  const step = (delta: number) => {
    haptic('tap')
    onChange(value + delta)
  }
  const button = 'grid size-11 place-items-center rounded-xl active:bg-sunken disabled:opacity-35'
  return (
    <div role="group" aria-label={`${label}: miqdori`} className={`flex items-center justify-between rounded-xl bg-tint ${wide ? 'w-full' : ''}`}>
      <button type="button" className={button} aria-label="Kamaytirish" onClick={() => step(-1)}><Minus className="size-5" /></button>
      <span aria-live="polite" className="min-w-7 text-center font-semibold tabular-nums">{value}</span>
      <button type="button" className={button} aria-label="Ko'paytirish" disabled={value >= max} onClick={() => step(1)}><Plus className="size-5" /></button>
    </div>
  )
}

export function Notice({ tone = 'warn', children }: { tone?: 'warn' | 'bad'; children: ReactNode }) {
  return (
    <p role="alert" className={`flex gap-2 rounded-2xl bg-warn-tint p-3.5 text-[15px] leading-snug ${tone === 'bad' ? 'text-bad' : 'text-warn'}`}>
      <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  )
}

export function Loading() {
  return (
    <div role="status" aria-label="Yuklanmoqda" className="grid place-items-center py-24 text-water">
      <LoaderCircle className="size-8 animate-spin" />
    </div>
  )
}

export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div className="space-y-3 py-12">
      <Notice tone="bad">{errorText(error)}</Notice>
      <Button variant="soft" onClick={onRetry}>Qayta yuklash</Button>
    </div>
  )
}

export function Empty({ picture, title, text, children }: { picture?: ReactNode; title: string; text: string; children?: ReactNode }) {
  return (
    <div className="mx-auto flex max-w-xs flex-col items-center py-14 text-center">
      {picture}
      <h2 className="mt-5 text-xl font-bold">{title}</h2>
      <p className="mt-1.5 mb-6 text-muted">{text}</p>
      {children}
    </div>
  )
}

export function Title({ children }: { children: ReactNode }) {
  return <h1 className="mb-4 text-[26px] leading-tight font-bold">{children}</h1>
}

export function Card({ title, children, className = '' }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl bg-card p-4 ${className}`}>
      {title && <h2 className="mb-3 text-[17px] font-bold">{title}</h2>}
      {children}
    </section>
  )
}

export function Field({ label, error, className = '', ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) {
  return (
    <label className={`block ${className}`}>
      <span className="mb-1.5 block text-sm text-muted">{label}</span>
      <input
        className={`h-12 w-full rounded-xl border bg-card px-3.5 text-base ${error ? 'border-bad' : 'border-line'}`}
        aria-invalid={Boolean(error)}
        {...rest}
      />
      {error && <span className="mt-1 block text-sm text-bad">{error}</span>}
    </label>
  )
}

export function Row({ label, value, strong = false }: { label: string; value: ReactNode; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-4 py-1 ${strong ? 'mt-1 border-t border-line pt-3 text-lg font-bold' : 'text-[15px]'}`}>
      <span className={strong ? '' : 'text-muted'}>{label}</span>
      <span className="text-right tabular-nums">{value}</span>
    </div>
  )
}

/** Main action, always reachable with the thumb. */
export function BottomBar({ children }: { children: ReactNode }) {
  return (
    <div className="sticky bottom-0 z-20 -mx-4 mt-6 border-t border-line bg-page px-4 pt-3 pb-[max(.75rem,env(safe-area-inset-bottom))]">
      {children}
    </div>
  )
}
