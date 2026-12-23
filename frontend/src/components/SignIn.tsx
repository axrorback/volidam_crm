import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { ApiError, login } from '../api/client'
import { initData, webApp } from '../lib/telegram'
import { Bottle } from './Bottle'
import { Button, Empty, LoadError, Loading } from './ui'

type Texts = { title: string; text: string }

/** Shows the app once Telegram has signed the person in, and says what to do when it cannot. */
export function SignIn({ outside, refused, children }: { outside: Texts; refused: Record<string, Texts>; children: ReactNode }) {
  const signedInWithTelegram = Boolean(initData())
  const session = useQuery({
    queryKey: ['session'],
    queryFn: async () => {
      await login()
      return true
    },
    enabled: signedInWithTelegram,
    staleTime: Infinity,
  })
  const picture = <Bottle volume={19} className="h-40" />

  if (!signedInWithTelegram) return <Empty picture={picture} {...outside} />
  if (session.isPending) return <Loading />
  if (session.error) {
    const texts = session.error instanceof ApiError ? refused[session.error.code] : undefined
    if (!texts) return <div className="mx-auto max-w-md px-4"><LoadError error={session.error} onRetry={() => session.refetch()} /></div>
    return (
      <Empty picture={picture} {...texts}>
        <Button onClick={() => webApp()?.close()}>Botga qaytish</Button>
      </Empty>
    )
  }
  return children
}
