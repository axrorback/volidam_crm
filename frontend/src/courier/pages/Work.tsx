import { Banknote, ChevronRight, CircleCheck, MapPin, MapPinOff } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useToastError } from '../../components/Toast'
import { Button, Card, Empty, LoadError, Loading } from '../../components/ui'
import { money } from '../../lib/format'
import { addressLine } from '../../lib/orders'
import { haptic, openLocationSettings } from '../../lib/telegram'
import { retryLocation, serverNow, useLive } from '../live'
import { OfferCard } from '../Offers'
import { useActiveOrders, useOffers, useProfile, useShift } from '../queries'
import { StopsMap } from '../StopsMap'
import type { CourierOrder, Profile } from '../types'
import { cashDue, distanceM, distanceText, durationText, target, taskText } from '../work'

function useMinuteTick() {
  const [, tick] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => tick((n) => n + 1), 60_000)
    return () => clearInterval(timer)
  }, [])
}

function Shift({ profile }: { profile: Profile }) {
  useMinuteTick()
  const shift = useShift()
  const toastError = useToastError()
  const [asking, setAsking] = useState(false)
  const online = profile.is_online

  function change(next: boolean) {
    setAsking(false)
    haptic('tap')
    shift.mutate(next, { onError: toastError })
  }

  if (!online) {
    return (
      <Card>
        <p className="mb-4 text-muted">Buyurtma olish uchun ishni boshlang. Yaqin buyurtmalarni topish uchun joylashuvingiz kerak bo'ladi.</p>
        <Button busy={shift.isPending} onClick={() => change(true)}>Ishni boshlash</Button>
      </Card>
    )
  }
  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <p className="flex items-center gap-2.5">
          <span aria-hidden className="size-3 rounded-full bg-ok ring-4 ring-ok/20" />
          <span>
            <b>Ishdasiz</b>
            {profile.last_online_at && <span className="block text-[15px] text-muted">{durationText(serverNow() - new Date(profile.last_online_at).getTime())}</span>}
          </span>
        </p>
        {!asking && (
          <Button variant="soft" className="w-auto!" busy={shift.isPending} onClick={() => (profile.active_orders ? setAsking(true) : change(false))}>
            Tugatish
          </Button>
        )}
      </div>
      {asking && (
        <div className="mt-4">
          <p className="mb-3">Sizda {profile.active_orders} ta faol buyurtma bor. Ishni baribir tugatasizmi?</p>
          <div className="grid grid-cols-2 gap-2">
            <Button variant="soft" onClick={() => setAsking(false)}>Yo'q</Button>
            <Button variant="danger" onClick={() => change(false)}>Ha, tugatish</Button>
          </div>
        </div>
      )}
    </Card>
  )
}

function LocationProblem() {
  const problem = useLive((s) => s.locationProblem)
  if (!problem) return null
  return (
    <section role="alert" className="rounded-2xl bg-warn-tint p-4 text-warn">
      <p className="flex gap-2 leading-snug">
        <MapPinOff className="mt-0.5 size-5 shrink-0" aria-hidden />
        {problem === 'denied'
          ? "Joylashuvingiz ko'rinmayapti, shuning uchun yangi takliflar kelmaydi."
          : 'GPS aniqligi past. Ochiqroq joyga chiqing.'}
      </p>
      {problem === 'denied' && (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Button variant="soft" onClick={openLocationSettings}>Sozlamalar</Button>
          <Button onClick={retryLocation}>Qayta urinish</Button>
        </div>
      )}
    </section>
  )
}

function OrderCard({ order }: { order: CourierOrder }) {
  const position = useLive((s) => s.position)
  return (
    <Link to={`/orders/${order.id}`} className="flex items-center gap-3 rounded-2xl bg-card p-4 active:bg-sunken">
      <span className="min-w-0 flex-1">
        <b className="block text-[17px]">{taskText(order)}</b>
        <span className="mt-1 flex gap-1.5 text-[15px] leading-snug"><MapPin className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />{addressLine(order.delivery_address)}</span>
        <span className="mt-1.5 flex flex-wrap gap-x-4 text-[15px] text-muted">
          {position && <span>{distanceText(distanceM(position, target(order)))}</span>}
          {cashDue(order)
            ? <span className="flex items-center gap-1 font-semibold text-ink"><Banknote className="size-4" aria-hidden />{money(order.settlement.due)}</span>
            : <span className="flex items-center gap-1 text-ok"><CircleCheck className="size-4" aria-hidden />To'langan</span>}
        </span>
      </span>
      <ChevronRight className="size-5 shrink-0 text-muted" aria-hidden />
    </Link>
  )
}

export function Work() {
  const profile = useProfile()
  const orders = useActiveOrders()
  const { data: offers = [] } = useOffers()
  const position = useLive((s) => s.position)
  const navigate = useNavigate()
  const failed = profile.error ?? orders.error
  if (failed && !(profile.data && orders.data)) {
    return <LoadError error={failed} onRetry={() => { void profile.refetch(); void orders.refetch() }} />
  }
  if (!profile.data || !orders.data) return <Loading />

  const online = profile.data.is_online
  const active = orders.data
  return (
    <div className="space-y-4">
      <h1 className="text-[26px] leading-tight font-bold">{profile.data.full_name}</h1>
      {offers.map((offer) => <OfferCard key={offer.offer_id} offer={offer} />)}
      <Shift profile={profile.data} />
      {online && <LocationProblem />}
      {active.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold">Faol buyurtmalar</h2>
          <StopsMap stops={active.map((order) => ({ ...target(order), id: order.id }))} me={online ? position : null} onOpen={(id) => navigate(`/orders/${id}`)} />
          {active.map((order) => <OrderCard key={order.id} order={order} />)}
        </section>
      )}
      {online && !active.length && !offers.length && (
        <Empty title="Buyurtma kutilmoqda" text="Yaqin atrofda buyurtma chiqsa, shu yerda va botda ko'rinadi. Ilovani yopsangiz, botda jonli joylashuvni ulashing." />
      )}
    </div>
  )
}
