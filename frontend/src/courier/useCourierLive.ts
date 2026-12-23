import { useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef } from 'react'

import { ApiError, request } from '../api/client'
import { useToast } from '../components/Toast'
import { currentPosition, haptic, type Position } from '../lib/telegram'
import { useLive } from './live'
import {
  addOffer, refreshAll, refreshNotifications, refreshWork, removeOffer, setOffers, useProfile,
} from './queries'
import { openSocket, type SocketEvent } from './socket'
import type { Offer } from './types'

const LOCATION_EVERY_MS = 15_000

function locationAnswer(code: string | null) {
  if (code === 'LOCATION_LOW_ACCURACY') useLive.setState({ locationProblem: 'accuracy' })
  else if (code === null) useLive.setState({ locationProblem: null })
}

function handle(client: QueryClient, toast: (text: string) => void, { type, payload }: SocketEvent) {
  switch (type) {
    case 'pong':
      useLive.setState({ clockOffset: (payload as { ts: number }).ts * 1000 - Date.now() })
      return
    case 'offers.snapshot':
      setOffers(client, (payload as { offers: Offer[] }).offers)
      return
    case 'offer.new':
    case 'offer.batch':
      haptic('success')
      addOffer(client, payload as Offer)
      void refreshWork(client)
      return
    case 'offer.withdrawn':
    case 'offer.expired':
      removeOffer(client, (payload as { offer_id: string }).offer_id)
      void refreshWork(client)
      return
    case 'order.status':
    case 'order.cancelled':
    case 'order.unassigned':
    case 'delivery.proof_rejected':
      void refreshWork(client)
      return
    case 'notification.new': {
      const { type: kind, title, body } = payload as { type: string; title: string; body: string }
      void refreshNotifications(client)
      if (kind === 'courier.assigned') return // the offer card already shows it
      haptic('success')
      toast(`${title}. ${body}`)
      return
    }
    case 'location.ack':
      locationAnswer(null)
      return
    case 'error':
      locationAnswer((payload as { code: string }).code)
  }
}

/** Keeps the app in step with the server and, during a shift, reports the courier's position. Use once. */
export function useCourierLive() {
  const client = useQueryClient()
  const toast = useToast()
  const socket = useRef<ReturnType<typeof openSocket> | null>(null)
  const online = useProfile().data?.is_online ?? false
  const attempt = useLive((s) => s.locationAttempt)

  useEffect(() => {
    socket.current = openSocket('/ws/courier/', {
      onEvent: (event) => handle(client, toast, event),
      onLost: () => useLive.setState({ offline: true }),
      onOpen: (reconnected) => {
        const missed = reconnected || useLive.getState().offline
        useLive.setState({ offline: false })
        if (missed) void refreshAll(client)
      },
    })
    return () => socket.current?.close()
  }, [client, toast])

  const report = useCallback(async ({ latitude, longitude, accuracy }: Position) => {
    const point = { latitude, longitude, accuracy }
    if (socket.current?.send({ type: 'location.update', ...point })) return
    try {
      await request('/courier/location/', { method: 'POST', body: point })
      locationAnswer(null)
    } catch (error) {
      if (error instanceof ApiError) locationAnswer(error.code)
    }
  }, [])

  useEffect(() => {
    if (!online) return
    let stopped = false
    let timer: ReturnType<typeof setTimeout>
    const tick = async () => {
      if (!document.hidden) {
        try {
          const position = await currentPosition()
          if (stopped) return
          useLive.setState({ position })
          await report(position)
        } catch {
          // Asking again and again would annoy: the page shows a button instead.
          if (!stopped) useLive.setState({ locationProblem: 'denied' })
          return
        }
      }
      if (!stopped) timer = setTimeout(tick, LOCATION_EVERY_MS)
    }
    void tick()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [online, attempt, report])
}
