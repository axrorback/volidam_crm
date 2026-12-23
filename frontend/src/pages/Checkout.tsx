import { Banknote, CreditCard, Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'

import { ApiError } from '../api/client'
import { useAddresses, useCart, useCheckout, useConfig, useMe } from '../api/queries'
import type { PaymentMethod } from '../api/types'
import { AddressText } from '../components/AddressCard'
import { LinkButton } from '../components/LinkButton'
import { useToast, useToastError } from '../components/Toast'
import { BottomBar, Button, Card, LoadError, Loading, Notice, Row, Title } from '../components/ui'
import { balanceLabel, cashToPay } from '../lib/balance'
import { money } from '../lib/format'
import { errorText } from '../lib/errors'
import { haptic, openExternal } from '../lib/telegram'

const METHODS: Record<PaymentMethod, { label: string; hint: string; icon: typeof Banknote }> = {
  CASH: { label: 'Naqd', hint: 'Kuryerga topshirganda', icon: Banknote },
  CLICK: { label: 'Click', hint: "Karta orqali, hozir to'lanadi", icon: CreditCard },
}

export function Checkout() {
  const { state } = useLocation() as { state: { addressId?: string } | null }
  const navigate = useNavigate()
  const cart = useCart()
  const addresses = useAddresses()
  const config = useConfig()
  const { data: me } = useMe()
  const checkout = useCheckout()
  const toast = useToast()
  const toastError = useToastError()
  const [picked, setPicked] = useState(state?.addressId ?? '')
  const [method, setMethod] = useState<PaymentMethod>('CASH')
  const [notes, setNotes] = useState('')

  const list = addresses.data ?? []
  const address = list.find((a) => a.id === picked) ?? list.find((a) => a.is_default) ?? list[0]
  const total = cart.data?.total
  const balance = method === 'CASH' ? Number(me?.balance ?? 0) : 0
  // One key per distinct order: pressing twice or retrying after a lost answer cannot order twice.
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  const key = useMemo(() => crypto.randomUUID(), [address?.id, method, notes, total])

  const failed = [cart, addresses, config].find((query) => query.error && !query.data)
  if (failed) return <LoadError error={failed.error} onRetry={() => failed.refetch()} />
  if (!cart.data || !addresses.data || !config.data) return <Loading />
  if (!cart.data.items.length && checkout.isIdle) return <Navigate to="/cart" replace />
  // The request failed but the cart was used: the order exists and only its answer was lost.
  if (!cart.data.items.length && checkout.isError) return <Navigate to="/orders" replace />

  const confirm = () => {
    if (!address) return
    checkout.mutate({ address_id: address.id, payment_method: method, notes: notes.trim(), key }, {
      onError: (error) => {
        toastError(error)
        if (error instanceof ApiError && ['CART_INVALID', 'CART_EMPTY'].includes(error.code)) navigate('/cart', { replace: true })
      },
      onSuccess: ({ id, click }) => {
        haptic('success')
        navigate(`/orders/${id}`, { replace: true, state: { created: true } })
        if (!click) return
        if ('payment_url' in click) openExternal(click.payment_url)
        else toast(errorText(new ApiError(click.error, 503)))
      },
    })
  }

  return (
    <>
      <Title>Rasmiylashtirish</Title>
      <div className="space-y-4">
        <Card title="Qayerga yetkazamiz?">
          <div role="radiogroup" aria-label="Manzil" className="space-y-2">
            {list.map((a) => (
              <button
                key={a.id}
                type="button"
                role="radio"
                aria-checked={a.id === address?.id}
                onClick={() => setPicked(a.id)}
                className={`flex w-full rounded-xl border-2 p-3 ${a.id === address?.id ? 'border-water bg-tint' : 'border-line'}`}
              >
                <AddressText address={a} />
              </button>
            ))}
          </div>
          {list.length ? (
            <Link to="/addresses/new" state={{ checkout: true }} replace className="mt-2 flex min-h-11 items-center gap-2 font-medium text-water">
              <Plus className="size-5" aria-hidden /> Boshqa manzil
            </Link>
          ) : (
            <LinkButton to="/addresses/new" state={{ checkout: true }} replace><Plus className="size-5" aria-hidden /> Manzil qo'shish</LinkButton>
          )}
        </Card>
        <Card title="Qanday to'laysiz?">
          <div role="radiogroup" aria-label="To'lov turi" className="grid auto-cols-fr grid-flow-col gap-2">
            {config.data.payment_methods.map((value) => {
              const { label, hint, icon: Icon } = METHODS[value]
              return (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={method === value}
                  onClick={() => setMethod(value)}
                  className={`rounded-xl border-2 p-3 text-left ${method === value ? 'border-water bg-tint' : 'border-line'}`}
                >
                  <Icon className="mb-1.5 size-6 text-water" aria-hidden />
                  <b className="block font-semibold">{label}</b>
                  <span className="block text-sm text-muted">{hint}</span>
                </button>
              )
            })}
          </div>
        </Card>
        <Card title="Izoh">
          <textarea
            aria-label="Buyurtmaga izoh"
            rows={2}
            maxLength={500}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            placeholder="Masalan: 18:00 dan keyin olib keling"
            className="w-full resize-none rounded-xl border border-line bg-card p-3 text-base"
          />
        </Card>
        <Card>
          <Row label={`Mahsulotlar, ${cart.data.item_count} ta`} value={money(Number(cart.data.subtotal) - Number(cart.data.discount))} />
          <Row label="Yetkazish" value={Number(cart.data.delivery_fee) ? money(cart.data.delivery_fee) : 'Bepul'} />
          <Row strong label="Jami" value={money(cart.data.total)} />
          {balance !== 0 && (
            <>
              <Row label={balanceLabel(balance)} value={money(Math.abs(balance))} />
              <Row label="Kuryerga berasiz" value={<b>{money(cashToPay(cart.data.total, balance))}</b>} />
            </>
          )}
        </Card>
        {!cart.data.is_valid && checkout.isIdle && <Notice>Savatdagi mahsulotlar o'zgardi. <Link to="/cart" className="underline">Savatni tekshiring</Link>.</Notice>}
      </div>
      <BottomBar>
        <Button busy={checkout.isPending} disabled={!address || !cart.data.is_valid} onClick={confirm}>
          {method === 'CLICK' ? `Click bilan to'lash, ${money(cart.data.total)}` : `Buyurtma berish, ${money(cart.data.total)}`}
        </Button>
      </BottomBar>
    </>
  )
}
