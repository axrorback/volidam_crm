import { Camera, LoaderCircle, MapPin } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'

import { useConfig } from '../../api/queries'
import { useToast, useToastError } from '../../components/Toast'
import { BottomBar, Button, Card, LoadError, Loading, Title } from '../../components/ui'
import { currentPosition, haptic, type Position } from '../../lib/telegram'
import { shrink, takenAt } from '../photo'
import { useCompleteDelivery, useCourierOrder } from '../queries'
import { cashDue, distanceM, distanceText } from '../work'

type Photo = { file: File; preview: string }

export function Deliver() {
  const { id = '' } = useParams()
  const { data: order, error, refetch } = useCourierOrder(id)
  const { data: config } = useConfig()
  const complete = useCompleteDelivery(id)
  const toast = useToast()
  const toastError = useToastError()
  const navigate = useNavigate()
  const [position, setPosition] = useState<Position | null>(null)
  const [locating, setLocating] = useState(true)
  const [photo, setPhoto] = useState<Photo | null>(null)
  const [note, setNote] = useState('')

  useEffect(() => {
    if (!locating) return
    let stopped = false
    currentPosition().catch(() => null).then((found) => {
      if (stopped) return
      setPosition(found)
      setLocating(false)
    })
    return () => {
      stopped = true
    }
  }, [locating])
  useEffect(() => () => {
    if (photo) URL.revokeObjectURL(photo.preview)
  }, [photo])

  if (error && !order) return <LoadError error={error} onRetry={() => refetch()} />
  if (!order || !config) return <Loading />
  if ((complete.isIdle || complete.isError) && (order.status !== 'ON_THE_WAY' || order.delivery_review === 'PENDING' || cashDue(order))) {
    return <Navigate to={`/orders/${id}`} replace />
  }

  async function submit() {
    if (!position) return
    const form = new FormData()
    form.set('latitude', String(position.latitude))
    form.set('longitude', String(position.longitude))
    if (position.accuracy !== null) form.set('accuracy', String(position.accuracy))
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
          : `Manzildan ${distanceText(result.verification.distance_m)} uzoqdasiz, shuning uchun administrator tekshiradi.`)
        navigate(delivered ? '/' : `/orders/${id}`, { replace: true })
      },
    })
  }

  const needsPhoto = config.delivery_photo_required && !photo
  return (
    <div className="space-y-4">
      <Title>Yetkazishni yakunlash</Title>
      <Card title="Rasm">
        <label className="grid min-h-44 cursor-pointer place-items-center overflow-hidden rounded-xl bg-tint text-center font-semibold has-focus-visible:outline-2 has-focus-visible:outline-water">
          {photo
            ? <img src={photo.preview} alt="Yetkazilgan suv" className="max-h-72 w-full object-cover" />
            : <span className="p-4"><Camera className="mx-auto mb-2 size-8 text-water" aria-hidden />Yetkazilgan suvni rasmga oling</span>}
          <input
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            aria-label="Rasmga olish"
            onChange={(event) => {
              const file = event.target.files?.[0]
              if (file) setPhoto({ file, preview: URL.createObjectURL(file) })
              event.target.value = '' // the same button takes the photo again
            }}
          />
        </label>
        {photo && <p className="mt-2 text-center text-[15px] text-muted">Qayta olish uchun rasmni bosing</p>}
      </Card>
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
      <textarea
        aria-label="Izoh"
        rows={2}
        maxLength={500}
        value={note}
        onChange={(event) => setNote(event.target.value)}
        placeholder="Izoh (ixtiyoriy)"
        className="w-full resize-none rounded-xl border border-line bg-card p-3 text-base"
      />
      <BottomBar>
        <Button busy={complete.isPending} disabled={!position || needsPhoto} onClick={() => void submit()}>Yetkazdim</Button>
      </BottomBar>
    </div>
  )
}
