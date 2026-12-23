import { Navigation, Phone } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { useToast, useToastError } from '../../components/Toast'
import { BottomBar, Button, Card, LoadError, Loading, Notice, Row } from '../../components/ui'
import { dateTime, litres, money } from '../../lib/format'
import { addressLine } from '../../lib/orders'
import { haptic, openExternal } from '../../lib/telegram'
import { useLive } from '../live'
import { useCourierOrder, useOrderAction, type OrderAction } from '../queries'
import { StopsMap } from '../StopsMap'
import type { CourierOrder } from '../types'
import { cashDue, FAIL_REASONS, routeUrl, STAGES, target, taskText } from '../work'

const ON_MY_WAY = ['ASSIGNED', 'ACCEPTED', 'PICKED_UP', 'ON_THE_WAY']

function Progress({ order }: { order: CourierOrder }) {
  const current = STAGES.findIndex((stage) => stage.status === order.status)
  if (current < 0) return null
  return (
    <ol className="grid grid-cols-3 gap-1.5">
      {STAGES.map(({ label }, index) => (
        <li key={label} aria-current={index === current ? 'step' : undefined} className={`text-sm ${index === current ? 'font-bold' : 'text-muted'}`}>
          <span aria-hidden className={`mb-1 block h-1.5 rounded-full ${index <= current ? 'bg-water' : 'bg-line'}`} />
          {label}
        </li>
      ))}
    </ol>
  )
}

const ACTION = 'flex min-h-12 items-center justify-center gap-2 rounded-2xl bg-tint px-4 font-semibold active:scale-[.98]'

function Contact({ order }: { order: CourierOrder }) {
  const place = target(order)
  const { phone } = order.customer
  return (
    <div className={`grid gap-2 ${phone ? 'grid-cols-2' : ''}`}>
      <button type="button" className={ACTION} onClick={() => openExternal(routeUrl(place))}>
        <Navigation className="size-5" aria-hidden /> Yo'nalish
      </button>
      {phone && <a href={`tel:${phone}`} className={ACTION}><Phone className="size-5" aria-hidden /> Qo'ng'iroq</a>}
    </div>
  )
}

function useRun(id: string) {
  const mutation = useOrderAction(id)
  const toastError = useToastError()
  // Not `mutate` callbacks: a socket event may replace this page before the answer arrives.
  const run = async (action: OrderAction, onSuccess?: () => void) => {
    try {
      await mutation.mutateAsync(action)
      haptic('success')
      onSuccess?.()
    } catch (error) {
      toastError(error)
    }
  }
  return { run, busy: mutation.isPending }
}

/** The one thing to do now, always under the thumb. */
function NextStep({ order }: { order: CourierOrder }) {
  const { run, busy } = useRun(order.id)
  const navigate = useNavigate()
  if (order.delivery_review === 'PENDING') return null
  const step = () => {
    switch (order.status) {
      case 'ASSIGNED':
        return (
          <div className="grid grid-cols-[auto_1fr] gap-2">
            <Button variant="soft" disabled={busy} onClick={() => void run({ action: 'reject' }, () => navigate('/', { replace: true }))}>Rad etish</Button>
            <Button busy={busy} onClick={() => void run({ action: 'accept' })}>Qabul qilish</Button>
          </div>
        )
      case 'ACCEPTED':
        return <Button busy={busy} onClick={() => void run({ action: 'pickup' })}>Yukni oldim</Button>
      case 'PICKED_UP':
        return <Button busy={busy} onClick={() => void run({ action: 'start' })}>Yo'lga chiqdim</Button>
      case 'ON_THE_WAY':
        return <Link to="deliver" className="flex min-h-12 items-center justify-center rounded-2xl bg-water px-5 font-semibold text-on-water">Yetkazishni yakunlash</Link>
      default:
        return null
    }
  }
  const content = step()
  return content && <BottomBar>{content}</BottomBar>
}

function Money({ order }: { order: CourierOrder }) {
  const { collected, due } = order.settlement
  const balance = Number(order.settlement.balance ?? 0)
  const difference = collected === null ? 0 : Number(collected) - Number(order.total_amount)
  return (
    <>
      {(balance !== 0 || difference !== 0) && <Row label="Buyurtma" value={money(order.total_amount)} />}
      {balance !== 0 && <Row label={balance < 0 ? 'Mijozning oldingi qarzi' : "Mijozning ortiqcha to'lovi"} value={<b className={balance < 0 ? 'text-bad' : 'text-ok'}>{money(Math.abs(balance))}</b>} />}
      {cashDue(order)
        ? <Row strong label="Mijozdan olinadi" value={money(due)} />
        : <Row strong label={collected === null ? "To'langan" : 'Naqd olindi'} value={money(collected ?? order.total_amount)} />}
      {difference !== 0 && <Row label={difference < 0 ? 'Kam olindi' : 'Ortiqcha olindi'} value={money(Math.abs(difference))} />}
    </>
  )
}

/** Said at the top, so that the courier knows before ringing the bell. */
function BalanceNotice({ order }: { order: CourierOrder }) {
  const balance = Number(order.settlement.balance ?? 0)
  if (!balance) return null
  const what = balance < 0 ? `Mijozning ${money(-balance)} qarzi bor.` : `Mijoz oldin ${money(balance)} ortiqcha to'lagan.`
  return <Notice>{what} {cashDue(order) ? `Hammasi bo'lib ${money(order.settlement.due)} oling.` : "Bu buyurtma to'langan."}</Notice>
}

function Notes({ order }: { order: CourierOrder }) {
  if (!order.customer_notes.length && !order.courier_note) return null
  return (
    <Card title="Kuryer izohlari">
      <ul className="space-y-3">
        {order.courier_note && <li>{order.courier_note}<span className="block text-[15px] text-muted">Shu buyurtmada</span></li>}
        {order.customer_notes.map((note) => (
          <li key={note.id}>{note.text}<span className="block text-[15px] text-muted">{note.courier_name}, {dateTime(note.created_at)}</span></li>
        ))}
      </ul>
    </Card>
  )
}

function Release({ order }: { order: CourierOrder }) {
  const { run, busy } = useRun(order.id)
  const toast = useToast()
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  if (order.status !== 'ACCEPTED') return null
  if (!asking) return <Button variant="danger" onClick={() => setAsking(true)}>Buyurtmani qaytarish</Button>
  return (
    <Card title="Buyurtma qaytarilsinmi?">
      <p className="mb-3 text-[15px] text-muted">U boshqa kuryerga taklif qilinadi.</p>
      <div className="grid grid-cols-2 gap-2">
        <Button variant="soft" onClick={() => setAsking(false)}>Yo'q, qolsin</Button>
        <Button
          variant="danger"
          busy={busy}
          onClick={() => void run({ action: 'release', body: { reason: 'Kuryer ilovada qaytardi' } }, () => {
            toast('Buyurtma boshqa kuryerga topshiriladi.')
            navigate('/', { replace: true })
          })}
        >
          Ha, qaytaraman
        </Button>
      </div>
    </Card>
  )
}

function Fail({ order }: { order: CourierOrder }) {
  const { run, busy } = useRun(order.id)
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [note, setNote] = useState('')
  if (order.status !== 'ON_THE_WAY' || order.delivery_review === 'PENDING') return null
  if (!open) return <Button variant="danger" onClick={() => setOpen(true)}>Yetkazib bo'lmadi</Button>
  return (
    <Card title="Nega yetkazib bo'lmadi?">
      <fieldset className="mb-3">
        <legend className="sr-only">Sabab</legend>
        {FAIL_REASONS.map(([code, label]) => (
          <label key={code} className="flex min-h-12 items-center gap-3">
            <input type="radio" name="reason" checked={reason === code} onChange={() => setReason(code)} className="size-5 accent-water" />
            {label}
          </label>
        ))}
      </fieldset>
      <textarea
        aria-label="Izoh"
        rows={2}
        maxLength={500}
        value={note}
        onChange={(event) => setNote(event.target.value)}
        placeholder="Izoh (ixtiyoriy)"
        className="mb-3 w-full resize-none rounded-xl border border-line bg-card p-3 text-base"
      />
      <div className="grid grid-cols-2 gap-2">
        <Button variant="soft" onClick={() => setOpen(false)}>Ortga</Button>
        <Button variant="danger" busy={busy} disabled={!reason} onClick={() => void run({ action: 'fail', body: { reason, note } })}>Yuborish</Button>
      </div>
    </Card>
  )
}

export function OrderPage() {
  const { id = '' } = useParams()
  const { data: order, error, refetch } = useCourierOrder(id)
  const position = useLive((s) => s.position)
  if (error && !order) return <LoadError error={error} onRetry={() => refetch()} />
  if (!order) return <Loading />

  const working = ON_MY_WAY.includes(order.status)
  const place = target(order)
  const address = order.delivery_address
  return (
    <div className="space-y-4">
      <header>
        <p className="text-muted">{order.order_number}</p>
        <h1 className="text-[26px] leading-tight font-bold">{taskText(order)}</h1>
      </header>
      <Progress order={order} />
      <BalanceNotice order={order} />
      {order.delivery_review === 'PENDING' && <Notice>Siz manzildan uzoqda turib yakunladingiz. Natijani shu yerda va botda bildiramiz.</Notice>}
      {working && <StopsMap stops={[place]} me={position} />}
      {working && <Contact order={order} />}
      {place.id !== order.id && <Card title="Ombor"><b>{place.title}</b><p className="text-[15px] text-muted">{order.warehouse?.address}</p></Card>}
      <Card title={order.customer.full_name}>
        <p>{addressLine(address)}</p>
        {address.instructions && <p className="mt-2 text-[15px] text-muted">{address.instructions}</p>}
        {order.notes && <p className="mt-2 rounded-xl bg-tint p-3 text-[15px]">{order.notes}</p>}
      </Card>
      <Notes order={order} />
      <Card title="Yuk">
        {order.items.map((item) => (
          <Row key={`${item.product_name}-${item.volume_liters}`} label={`${item.product_name}, ${litres(item.volume_liters)}`} value={`${item.quantity} dona`} />
        ))}
        <Money order={order} />
      </Card>
      <Release order={order} />
      <Fail order={order} />
      <NextStep order={order} />
    </div>
  )
}
