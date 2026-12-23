import { LocateFixed } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'

import { reverseGeocode, useAddresses, useDeleteAddress, useSaveAddress } from '../api/queries'
import type { Address, AddressInput, AddressTitle } from '../api/types'
import { PointPicker, type Point } from '../components/Map'
import { useToast, useToastError } from '../components/Toast'
import { BottomBar, Button, Field, Loading, Title } from '../components/ui'
import { currentPosition, haptic } from '../lib/telegram'

const TASHKENT: Point = { latitude: 41.311081, longitude: 69.240562 }
const TITLES: { value: AddressTitle; label: string }[] = [
  { value: 'HOME', label: 'Uy' }, { value: 'WORK', label: 'Ish' }, { value: 'OTHER', label: 'Boshqa' },
]
const EMPTY: AddressInput = {
  title: 'HOME', label: '', full_address: '', entrance: '', floor: '', apartment: '', instructions: '', ...TASHKENT,
}

function Form({ existing }: { existing?: Address }) {
  const [value, setValue] = useState<AddressInput>(existing ?? EMPTY)
  const [chosen, setChosen] = useState(Boolean(existing))
  const [locating, setLocating] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const typed = useRef(Boolean(existing)) // never replace an address the customer wrote
  const lookup = useRef(0)
  const save = useSaveAddress(existing?.id)
  const remove = useDeleteAddress()
  const navigate = useNavigate()
  const toast = useToast()
  const toastError = useToastError()
  const { state } = useLocation() as { state: { checkout?: boolean } | null }

  const set = (patch: Partial<AddressInput>) => setValue((current) => ({ ...current, ...patch }))

  const moveTo = async (point: Point, accuracy: number | null = null) => {
    set({ ...point, gps_accuracy: accuracy })
    setChosen(true)
    if (typed.current) return
    const mine = ++lookup.current
    const result = await reverseGeocode(point.latitude, point.longitude).catch(() => null)
    if (mine !== lookup.current || typed.current || !result?.address) return
    const { road, house_number, neighbourhood, city, display_name } = result.address
    set({ full_address: [city, neighbourhood, road, house_number].filter(Boolean).join(', ') || display_name })
  }

  const locate = async (quiet = false) => {
    setLocating(true)
    try {
      const { latitude, longitude, accuracy } = await currentPosition()
      await moveTo({ latitude, longitude }, accuracy)
    } catch {
      if (!quiet) toast("Joylashuvni aniqlab bo'lmadi. Telefonda joylashuvga ruxsat bering yoki xaritani suring.")
    } finally {
      setLocating(false)
    }
  }

  const started = useRef(false)
  useEffect(() => {
    if (existing || started.current) return
    started.current = true
    void locate(true)
  })

  const missingAddress = !value.full_address.trim()
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    if (missingAddress) return
    if (!chosen) {
      toast('Xaritada yetkazish joyini belgilang.')
      return
    }
    save.mutate({ ...value, full_address: value.full_address.trim() }, {
      onError: toastError,
      onSuccess: (address) => {
        haptic('success')
        if (state?.checkout) navigate('/checkout', { replace: true, state: { addressId: address.id } })
        else navigate(-1)
      },
    })
  }

  const text = (name: 'label' | 'entrance' | 'floor' | 'apartment' | 'instructions', maxLength: number) => ({
    name, maxLength, value: value[name], onChange: (e: { target: { value: string } }) => set({ [name]: e.target.value }),
  })

  return (
    <form onSubmit={submit} noValidate>
      <Title>{existing ? 'Manzilni tahrirlash' : 'Yangi manzil'}</Title>
      <div className="overflow-hidden rounded-2xl bg-card">
        <PointPicker point={value} zoom={existing ? 17 : 12} onMove={(point) => void moveTo(point)} />
        <div className="p-3">
          <Button variant="soft" busy={locating} onClick={() => locate()}>
            {!locating && <LocateFixed className="size-5" aria-hidden />} Mening joylashuvim
          </Button>
          <p className="mt-2 text-center text-sm text-muted">Xaritani suring: belgi yetkazish joyida tursin</p>
        </div>
      </div>
      <div className="mt-4 space-y-4">
        <Field
          label="Ko'cha va uy"
          name="full_address"
          maxLength={500}
          autoComplete="street-address"
          placeholder="Masalan: Chilonzor 9-kvartal, 12-uy"
          value={value.full_address}
          error={submitted && missingAddress ? "Ko'cha va uy raqamini yozing" : undefined}
          onChange={(event) => {
            typed.current = Boolean(event.target.value)
            set({ full_address: event.target.value })
          }}
        />
        <div className="grid grid-cols-3 gap-3">
          <Field label="Kirish" {...text('entrance', 20)} />
          <Field label="Qavat" inputMode="numeric" {...text('floor', 20)} />
          <Field label="Xonadon" {...text('apartment', 20)} />
        </div>
        <Field label="Kuryerga izoh" placeholder="Domofon kodi, mo'ljal" {...text('instructions', 500)} />
        <fieldset>
          <legend className="mb-1.5 text-sm text-muted">Manzil nomi</legend>
          <div className="grid grid-cols-3 gap-2">
            {TITLES.map(({ value: title, label }) => (
              <button
                key={title}
                type="button"
                aria-pressed={value.title === title}
                onClick={() => set({ title, label: title === 'OTHER' ? value.label : '' })}
                className={`min-h-11 rounded-xl font-medium ${value.title === title ? 'bg-ink text-page' : 'bg-card'}`}
              >
                {label}
              </button>
            ))}
          </div>
        </fieldset>
        {value.title === 'OTHER' && <Field label="Nomi" placeholder="Masalan: Ota-onam uyi" {...text('label', 64)} />}
        {existing && !existing.is_default && (
          <label className="flex min-h-11 items-center gap-3">
            <input type="checkbox" className="size-5 accent-(--c-water)" checked={Boolean(value.is_default)} onChange={(e) => set({ is_default: e.target.checked })} />
            Asosiy manzil qilish
          </label>
        )}
        {existing && (
          <Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate(existing.id, { onError: toastError, onSuccess: () => navigate(-1) })}>
            Manzilni o'chirish
          </Button>
        )}
      </div>
      <BottomBar><Button type="submit" busy={save.isPending}>Saqlash</Button></BottomBar>
    </form>
  )
}

export default function AddressForm() {
  const { id } = useParams()
  const { data } = useAddresses()
  if (!id) return <Form />
  if (!data) return <Loading />
  const existing = data.find((address) => address.id === id)
  return <Form key={id} existing={existing} />
}
