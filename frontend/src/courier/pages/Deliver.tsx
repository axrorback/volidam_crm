import { Camera, LoaderCircle, MapPin } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'

import type { Config } from '../../api/types'
import { useConfig } from '../../api/queries'
import { useToast, useToastError } from '../../components/Toast'
import { BottomBar, Button, Card, LoadError, Loading, Row, Title } from '../../components/ui'
import { groupDigits, money } from '../../lib/format'
import { currentPosition, haptic, type Position } from '../../lib/telegram'
import { shrink, takenAt } from '../photo'
import { useCompleteDelivery, useCourierOrder } from '../queries'
import type { CourierOrder } from '../types'
import { balanceAfter, cashDue, distanceM, distanceText } from '../work'

type Photo = { file: File; preview: string }

/** What the customer gave. The usual sum is filled in, and the result of any other sum shows at once. */
function Cash({ order, value, onChange }: { order: CourierOrder; value: string; onChange: (digits: string) => void }) {
  const { due, balance } = order.settlement
  const after = balanceAfter(order, value)
  return (
    <Card title="Qancha naqd oldingiz?">
      <label className="flex items-center gap-2 rounded-xl border-2 border-line bg-card px-4 focus-within:border-water">
        <input
          aria-label="Olingan summa"
          inputMode="numeric"
          autoComplete="off"
          value={groupDigits(value)}
          onChange={(event) => onChange(event.target.value.replace(/\D/g, '').slice(0, 9))}
          className="h-16 w-full min-w-0 bg-transparent text-[28px] font-bold tabular-nums outline-none"
        />
        <span className="text-lg text-muted">so'm</span>
      </label>
      <div className="mt-3">
        <Row label="Buyurtma" value={money(order.total_amount)} />
        {Number(balance) !== 0 && <Row label={Number(balance) < 0 ? 'Oldingi qarzi' : "Oldingi ortiqcha to'lovi"} value={money(Math.abs(Number(balance)))} />}
        <Row label="Olinishi kerak" value={<b>{money(due)}</b>} />
      </div>
      <p role="status" className={`mt-2 font-semibold ${after < 0 ? 'text-bad' : 'text-ok'}`}>
        {value === '' ? "Pul olmagan bo'lsangiz, 0 yozing" : after < 0 ? `Mijozning qarzi: ${money(-after)}` : after > 0 ? `Mijozning ortiqcha puli: ${money(after)}` : 'Hisob teng'}
      </p>
    </Card>
  )
}

function PhotoCard({ photo, required, onPick }: { photo: Photo | null; required: boolean; onPick: (photo: Photo) => void }) {
  return (
    <Card title={required ? 'Rasm' : 'Rasm (ixtiyoriy)'}>
      <label className={`grid cursor-pointer place-items-center overflow-hidden rounded-xl bg-tint text-center font-semibold has-focus-visible:outline-2 has-focus-visible:outline-water ${required ? 'min-h-44' : 'min-h-14'}`}>
        {photo
          ? <img src={photo.preview} alt="Yetkazilgan suv" className="max-h-72 w-full object-cover" />
          : <span className="flex items-center gap-2 p-4"><Camera className="size-6 text-water" aria-hidden />Rasmga olish</span>}
        <input
          type="file"
          accept="image/*"
          capture="environment"
          className="sr-only"
          aria-label="Rasmga olish"
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) onPick({ file, preview: URL.createObjectURL(file) })
            event.target.value = '' // the same button takes the photo again
          }}
        />
      </label>
      {photo && <p className="mt-2 text-center text-[15px] text-muted">Qayta olish uchun rasmni bosing</p>}
    </Card>
  )
}

function PlaceCard({ order, position, onFound }: { order: CourierOrder; position: Position | null; onFound: (position: Position | null) => void }) {
  const [locating, setLocating] = useState(true)
  useEffect(() => {
    if (!locating) return
    let stopped = false
    currentPosition().catch(() => null).then((found) => {
      if (stopped) return
      onFound(found)
      setLocating(false)
    })
    return () => {
      stopped = true
    }
  }, [locating, onFound])
  return (
    <Card title="Joylashuv">
      {locating && <p role="status" className="flex items-center gap-2 text-muted"><LoaderCircle className="size-5 animate-spin" aria-hidden /> Aniqlanmoqda</p>}
      {!locating && position && (
        <div className="flex items-center justify-between gap-3">
          <p className="flex items-center gap-2"><MapPin className="size-5 text-water" aria-hidden /> Manzildan {distanceText(distanceM(position, order.destination))}</p>
          <button type="button" className="min-h-11 px-2 font-semibold text-water" onClick={() => setLocating(true)}>Yangilash</button>
        </div>
      )}
      {!locating && !position && (
        <>
          <p className="mb-3 text-warn">Joylashuv aniqlanmadi. Telegram'ga joylashuv ruxsatini bering.</p>
          <Button variant="soft" onClick={() => setLocating(true)}>Qayta aniqlash</Button>
        </>
      )}
    </Card>
  )
}

function DeliverForm({ order, config }: { order: CourierOrder; config: Config }) {
  const complete = useCompleteDelivery(order.id)
  const toast = useToast()
  const toastError = useToastError()
  const navigate = useNavigate()
  const [takesCash] = useState(() => cashDue(order)) // the finished order must not hide the form halfway
  const [cash, setCash] = useState(() => String(Math.round(Number(order.settlement.due))))
  const [position, setPosition] = useState<Position | null>(null)
  const [photo, setPhoto] = useState<Photo | null>(null)
  const [note, setNote] = useState('')

  useEffect(() => () => {
    if (photo) URL.revokeObjectURL(photo.preview)
  }, [photo])

  if ((complete.isIdle || complete.isError) && (order.status !== 'ON_THE_WAY' || order.delivery_review === 'PENDING')) {
    return <Navigate to={`/orders/${order.id}`} replace />
  }

  async function submit() {
    const form = new FormData()
    if (takesCash) form.set('cash_amount', cash)
    if (position) {
      form.set('latitude', String(position.latitude))
      form.set('longitude', String(position.longitude))
      if (position.accuracy !== null) form.set('accuracy', String(position.accuracy))
    }
    form.set('captured_at', takenAt(photo?.file ?? null))
    form.set('capture_source', 'camera')
    form.set('note', note)
    if (photo) form.set('photo', await shrink(photo.file), 'proof.jpg')
    complete.mutate(form, {
      onError: toastError,
      onSuccess: (result) => {
        haptic('success')
        const delivered = result.order.status === 'DELIVERED'
        toast(delivered
          ? 'Yetkazildi! Mijozga xabar berdik.'
          : `Manzildan ${distanceText(result.verification.distance_m ?? 0)} uzoqdasiz, shuning uchun administrator tekshiradi.`)
        navigate(delivered ? '/' : `/orders/${order.id}`, { replace: true })
      },
    })
  }

  const ready = (!takesCash || cash !== '') && (!config.delivery_photo_required || photo) && (!config.delivery_location_required || position)
  return (
    <div className="space-y-4">
      <Title>Yetkazishni yakunlash</Title>
      {takesCash && <Cash order={order} value={cash} onChange={setCash} />}
      <Card title="Mijoz haqida izoh">
        <textarea
          aria-label="Izoh"
          rows={3}
          maxLength={500}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="Masalan: domofon ishlamaydi, qo'ng'iroq qiling"
          className="w-full resize-none rounded-xl border border-line bg-card p-3 text-base"
        />
        <p className="mt-1 text-[15px] text-muted">Administrator va keyingi safar kuryer ko'radi. Mijoz ko'rmaydi.</p>
      </Card>
      <PhotoCard photo={photo} required={config.delivery_photo_required} onPick={setPhoto} />
      {config.delivery_location_required && <PlaceCard order={order} position={position} onFound={setPosition} />}
      <BottomBar>
        <Button busy={complete.isPending} disabled={!ready} onClick={() => void submit()}>Yetkazdim</Button>
      </BottomBar>
    </div>
  )
}

export function Deliver() {
  const { id = '' } = useParams()
  const { data: order, error, refetch } = useCourierOrder(id)
  const { data: config } = useConfig()
  if (error && !order) return <LoadError error={error} onRetry={() => refetch()} />
  if (!order || !config) return <Loading />
  return <DeliverForm order={order} config={config} />
}
