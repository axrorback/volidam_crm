import { BellRing, MapPin } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { useToastError } from '../components/Toast'
import { Button } from '../components/ui'
import { money } from '../lib/format'
import { haptic } from '../lib/telegram'
import { serverNow } from './live'
import { useAnswerOffer, useOffers } from './queries'
import type { Offer } from './types'

const secondsLeft = (offer: Offer) => Math.max(0, Math.ceil((new Date(offer.expires_at).getTime() - serverNow()) / 1000))

function useSecondsLeft(offer: Offer): number {
  const [left, setLeft] = useState(() => secondsLeft(offer))
  useEffect(() => {
    const update = () => setLeft(secondsLeft(offer))
    update()
    const timer = setInterval(update, 1_000)
    return () => clearInterval(timer)
  }, [offer])
  return left
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

export function OfferCard({ offer }: { offer: Offer }) {
  const left = useSecondsLeft(offer)
  const [total] = useState(left)
  const answer = useAnswerOffer(offer.offer_id)
  const toastError = useToastError()
  const navigate = useNavigate()
  if (!left) return null
  const sum = offer.orders.reduce((all, order) => all + Number(order.total_amount), 0)
  const cash = offer.orders.some((order) => order.payment_method === 'CASH')

  async function accept() {
    try {
      // The socket may remove this card before the answer arrives, and `mutate` callbacks die with the card.
      await answer.mutateAsync(true)
      haptic('success')
      if (offer.orders.length === 1) navigate(`/orders/${offer.orders[0].order_id}`)
    } catch (error) {
      toastError(error)
    }
  }

  return (
    <article aria-label={offer.title} className="overflow-hidden rounded-2xl border-2 border-water bg-card">
      <div aria-hidden className="h-1.5 bg-tint">
        <div className="h-full bg-water transition-[width] duration-1000 ease-linear" style={{ width: `${(left / Math.max(total, 1)) * 100}%` }} />
      </div>
      <div className="p-4">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="text-lg font-bold">{offer.kind === 'ASSIGNMENT' ? 'Sizga biriktirildi' : offer.title}</h2>
          <span role="timer" className="text-lg font-bold text-water tabular-nums">{clock(left)}</span>
        </div>
        <ul className="my-3 space-y-2">
          {offer.orders.map((order) => (
            <li key={order.order_id} className="flex gap-2">
              <MapPin className="mt-0.5 size-5 shrink-0 text-water" aria-hidden />
              <span className="leading-snug">{order.address}<span className="block text-[15px] text-muted">{order.item_count} dona suv</span></span>
            </li>
          ))}
        </ul>
        <p className="mb-4 flex flex-wrap gap-x-4 text-[15px]">
          <span className="font-semibold">{money(sum)}{cash ? ' naqd' : ", to'langan"}</span>
          {offer.route_km !== null && <span className="text-muted">{offer.route_km} km, {Math.round(offer.estimated_minutes ?? 0)} daqiqa</span>}
        </p>
        <div className="grid grid-cols-[auto_1fr] gap-2">
          <Button variant="soft" disabled={answer.isPending} onClick={() => answer.mutate(false, { onError: toastError })}>Rad etish</Button>
          <Button busy={answer.isPending && answer.variables} disabled={answer.isPending} onClick={() => void accept()}>Qabul qilish</Button>
        </div>
      </div>
    </article>
  )
}

function Pill({ offer }: { offer: Offer }) {
  const left = useSecondsLeft(offer)
  if (!left) return null
  return (
    <Link to="/" className="sticky top-3 z-30 mb-3 flex min-h-12 items-center gap-2 rounded-2xl bg-water px-4 font-semibold text-on-water shadow-lg">
      <BellRing className="size-5" aria-hidden /> {offer.title}
      <span className="ml-auto tabular-nums">{clock(left)}</span>
    </Link>
  )
}

/** Shows a waiting offer on every page except the one that has the full card. */
export function OfferPill() {
  const { pathname } = useLocation()
  const { data: offers = [] } = useOffers()
  return pathname !== '/' && offers.length > 0 ? <Pill offer={offers[0]} /> : null
}
