import { Check, Phone, Star } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'

import {
  isFinal, useCancelOrder, useConfig, useMe, useOrder, useRateOrder, useRepeatOrder, useStartPayment, useTracking,
} from '../api/queries'
import type { Order } from '../api/types'
import { AddressText } from '../components/AddressCard'
import { useToast, useToastError } from '../components/Toast'
import { Button, Card, LoadError, Loading, Notice, Row } from '../components/ui'
import { balanceLabel, cashToPay } from '../lib/balance'
import { dateTime, litres, money } from '../lib/format'
import { CANCELLABLE, METHOD_TEXT, PAYMENT_TEXT, STATUS_TEXT, steps } from '../lib/orders'
import { haptic, openExternal } from '../lib/telegram'

const TrackingMap = lazy(() => import('../components/Map'))

function Timeline({ order }: { order: Order }) {
  return (
    <ol>
      {steps(order).map(({ label, state, at }, index, all) => (
        <li key={label} aria-current={state === 'current' ? 'step' : undefined} className="relative flex gap-3 pb-5 last:pb-0">
          {index < all.length - 1 && <span aria-hidden className={`absolute top-6 bottom-0 left-[11px] w-0.5 ${state === 'done' ? 'bg-water' : 'bg-line'}`} />}
          <span aria-hidden className={`grid size-6 shrink-0 place-items-center rounded-full border-2 ${state === 'done' ? 'border-water bg-water text-on-water' : state === 'current' ? 'border-water' : 'border-line'}`}>
            {state === 'done' && <Check className="size-4" strokeWidth={3} />}
            {state === 'current' && <span className="size-2.5 rounded-full bg-water" />}
          </span>
          <span className={`flex-1 ${state === 'next' ? 'text-muted' : ''} ${state === 'current' ? 'font-bold' : ''}`}>{label}</span>
          {at && <time dateTime={at} className="text-[15px] text-muted">{dateTime(at)}</time>}
        </li>
      ))}
    </ol>
  )
}

function Payment({ order }: { order: Order }) {
  const start = useStartPayment()
  const toastError = useToastError()
  if (order.status !== 'PENDING_PAYMENT') return null
  return (
    <Card title="To'lovni yakunlang">
      <p className="mb-3 text-[15px] text-muted">To'lov Click tomonidan tasdiqlangach, holat shu yerda o'zi yangilanadi. To'lagan bo'lsangiz, biroz kuting.</p>
      <Button
        busy={start.isPending}
        onClick={() => start.mutate(order.id, { onError: toastError, onSuccess: ({ payment_url }) => openExternal(payment_url) })}
      >
        Click bilan to'lash, {money(order.total_amount)}
      </Button>
    </Card>
  )
}

/** Cash only: what to prepare for the courier, and afterwards what was really paid. */
function CashRows({ order }: { order: Order }) {
  const { data: me } = useMe()
  if (order.payment_method !== 'CASH') return null
  const collected = order.payment?.collected_amount
  if (collected != null) {
    const difference = Number(collected) - Number(order.total_amount)
    if (!difference) return null
    return (
      <>
        <Row label="Kuryer oldi" value={money(collected)} />
        <Row label={difference < 0 ? "Kam to'landi" : "Ortiqcha to'landi"} value={<b className={difference < 0 ? 'text-bad' : 'text-ok'}>{money(Math.abs(difference))}</b>} />
      </>
    )
  }
  const balance = Number(me?.balance ?? 0)
  if (!balance || isFinal(order.status) || order.status === 'FAILED_DELIVERY') return null
  return (
    <>
      <Row label={balanceLabel(balance)} value={money(Math.abs(balance))} />
      <Row label="Kuryerga berasiz" value={<b>{money(cashToPay(order.total_amount, balance))}</b>} />
    </>
  )
}

function Courier({ order }: { order: Order }) {
  const { data } = useTracking(order.id, order.status === 'ON_THE_WAY' || order.status === 'PICKED_UP')
  if (!order.courier || isFinal(order.status)) return null
  const location = data?.courier?.location
  return (
    <Card title="Kuryer">
      {location && (
        <div className="mb-3">
          <Suspense fallback={<div className="h-56 rounded-xl bg-sunken" />}><TrackingMap destination={data.destination} courier={location} /></Suspense>
        </div>
      )}
      <div className="flex items-center justify-between gap-3">
        <span className="font-semibold">{order.courier.full_name}</span>
        {order.courier.phone && (
          <a href={`tel:${order.courier.phone}`} className="flex min-h-11 items-center gap-2 rounded-xl bg-tint px-4 font-semibold">
            <Phone className="size-5" aria-hidden /> Qo'ng'iroq
          </a>
        )}
      </div>
    </Card>
  )
}

function Rating({ order }: { order: Order }) {
  const rate = useRateOrder(order.id)
  const toast = useToast()
  const toastError = useToastError()
  const [comment, setComment] = useState(order.rating?.comment ?? '')
  const saved = order.rating?.stars ?? 0
  const stars = rate.isPending && rate.variables ? rate.variables.stars : saved
  if (order.status !== 'DELIVERED') return null
  return (
    <Card title={saved ? 'Bahoyingiz' : 'Yetkazish qanday bo\'ldi?'}>
      <div className="-ml-2 flex">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            aria-label={`${n} yulduz`}
            aria-pressed={n === stars}
            disabled={rate.isPending}
            onClick={() => {
              haptic('tap')
              rate.mutate({ stars: n }, { onError: toastError })
            }}
            className="grid size-12 place-items-center text-water"
          >
            <Star className="size-8" fill={n <= stars ? 'currentColor' : 'none'} />
          </button>
        ))}
      </div>
      {saved > 0 && (
        <div className="mt-2 space-y-2">
          <textarea
            aria-label="Sharh"
            rows={2}
            maxLength={500}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder="Nimani yaxshilasak bo'ladi?"
            className="w-full resize-none rounded-xl border border-line bg-card p-3 text-base"
          />
          {comment.trim() !== order.rating?.comment && (
            <Button
              variant="soft"
              busy={rate.isPending}
              onClick={() => rate.mutate({ stars: saved, comment }, { onError: toastError, onSuccess: () => toast('Rahmat! Sharhingiz saqlandi.') })}
            >
              Sharhni yuborish
            </Button>
          )}
        </div>
      )}
    </Card>
  )
}

function Cancel({ order }: { order: Order }) {
  const cancel = useCancelOrder(order.id)
  const toastError = useToastError()
  const [asking, setAsking] = useState(false)
  if (!CANCELLABLE.includes(order.status)) return null
  if (!asking) return <Button variant="danger" onClick={() => setAsking(true)}>Buyurtmani bekor qilish</Button>
  return (
    <Card title="Buyurtma bekor qilinsinmi?">
      {order.payment_status === 'PAID' && <p className="mb-3 text-[15px] text-muted">To'langan pul operator tekshiruvidan keyin qaytariladi.</p>}
      <div className="grid grid-cols-2 gap-2">
        <Button variant="soft" onClick={() => setAsking(false)}>Yo'q, qolsin</Button>
        <Button variant="danger" busy={cancel.isPending} onClick={() => cancel.mutate('Mijoz bekor qildi', { onError: toastError, onSuccess: () => setAsking(false) })}>
          Ha, bekor qilish
        </Button>
      </div>
    </Card>
  )
}

const STOPPED = ['CANCELLED', 'FAILED_DELIVERY', 'RETURNED']

export function OrderDetail() {
  const { id = '' } = useParams()
  const { state } = useLocation() as { state: { created?: boolean } | null }
  const { data: order, error, refetch } = useOrder(id)
  const { data: config } = useConfig()
  const repeat = useRepeatOrder()
  const navigate = useNavigate()
  const toastError = useToastError()
  if (error && !order) return <LoadError error={error} onRetry={() => refetch()} />
  if (!order) return <Loading />

  return (
    <div className="space-y-4 pb-8">
      <header>
        <p className="text-muted">{order.order_number}</p>
        <h1 className="text-[26px] leading-tight font-bold">
          {state?.created && order.status === 'CONFIRMED' ? 'Buyurtmangiz qabul qilindi' : STATUS_TEXT[order.status]}
        </h1>
      </header>
      <Payment order={order} />
      {STOPPED.includes(order.status)
        ? order.cancel_reason && <Notice>Sabab: {order.cancel_reason}</Notice>
        : order.status !== 'PENDING_PAYMENT' && <Card><Timeline order={order} /></Card>}
      <Courier order={order} />
      <Rating order={order} />
      <Card title="Tarkibi">
        {order.items.map((item) => (
          <Row key={item.id} label={`${item.product_name}, ${litres(item.volume_liters)} × ${item.quantity}`} value={money(item.total_price)} />
        ))}
        <Row label="Yetkazish" value={Number(order.delivery_fee) ? money(order.delivery_fee) : 'Bepul'} />
        <Row strong label="Jami" value={money(order.total_amount)} />
        <Row label="To'lov" value={`${METHOD_TEXT[order.payment_method]}. ${PAYMENT_TEXT[order.payment_status]}`} />
        <CashRows order={order} />
      </Card>
      <Card title="Manzil"><AddressText address={order.delivery_address} /></Card>
      {order.notes && <Card title="Izoh"><p>{order.notes}</p></Card>}
      {isFinal(order.status) && (
        <Button busy={repeat.isPending} onClick={() => repeat.mutate(order.id, { onError: toastError, onSuccess: () => navigate('/cart') })}>
          Yana buyurtma berish
        </Button>
      )}
      {config?.support_phone && (
        <a href={`tel:${config.support_phone}`} className="flex min-h-11 items-center justify-center gap-2 font-medium text-water">
          <Phone className="size-5" aria-hidden /> Yordam: {config.support_phone}
        </a>
      )}
      <Cancel order={order} />
    </div>
  )
}
