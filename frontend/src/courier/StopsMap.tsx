import { lazy, Suspense, type ComponentProps } from 'react'

import type { StopsMap as Map } from '../components/Map'

// The map library is large, so the first screen does not wait for it.
const Lazy = lazy(async () => ({ default: (await import('../components/Map')).StopsMap }))

export function StopsMap(props: ComponentProps<typeof Map>) {
  return (
    <Suspense fallback={<div className={`rounded-2xl bg-sunken ${props.className ?? 'h-56'}`} />}>
      <Lazy {...props} />
    </Suspense>
  )
}
