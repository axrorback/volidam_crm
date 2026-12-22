import { useIsMutating } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useCart, useConfig, useSetQuantity } from '../api/queries'
import type { CartLine } from '../api/types'
import { Bottle, ProductPicture } from '../components/Bottle'
import { MAX_QUANTITY } from '../components/BuyControl'
import { LinkButton } from '../components/LinkButton'
import { useToastError } from '../components/Toast'
import { Button, Card, Empty, LoadError, Loading, Notice, Row, Stepper, Title } from '../components/ui'
import { litres, money } from '../lib/format'

function issueText(line: CartLine): string | null {
  if (line.issues.includes('PRODUCT_INACTIVE')) return "Sotuvdan olingan. Savatdan o'chiring."
  if (line.quantity <= line.available_quantity) return null
  return line.available_quantity > 0
    ? `Omborda faqat ${line.available_quantity} dona bor. Miqdorni kamaytiring.`
    : "Hozircha tugagan. Savatdan o'chiring."
}

function Line({ line }: { line: CartLine }) {
  const change = useSetQuantity()
  const toastError = useToastError()
  const set = (quantity: number) => change.mutate({ productId: line.product.id, quantity }, { onError: toastError })
  const issue = issueText(line)
  return (
    <li className="flex gap-3 border-b border-line py-3.5 last:border-0">
      <Link to={`/products/${line.product.id}`} className="shrink-0">
        <ProductPicture image={line.product.image} volume={line.product.volume_liters} name={line.product.name} className="h-20 w-16" />
      </Link>
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <p className="leading-snug">{line.product.name}, {litres(line.product.volume_liters)}</p>
          <button type="button" aria-label={`${line.product.name}: savatdan o'chirish`} onClick={() => set(0)} className="-mt-2.5 -mr-2.5 grid size-11 shrink-0 place-items-center text-muted">
            <Trash2 className="size-5" />
          </button>
        </div>
        <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
          <Stepper label={line.product.name} value={line.quantity} max={Math.min(line.available_quantity, MAX_QUANTITY)} onChange={set} />
          <b className="tabular-nums">{money(line.line_total)}</b>
        </div>
        {issue && <p className="mt-2 text-sm text-bad">{issue}</p>}
      </div>
    </li>
  )
}

export function Cart() {
  const { data: cart, error, refetch } = useCart()
  const { data: config } = useConfig()
  const saving = useIsMutating({ mutationKey: ['cart'] }) > 0
  if (error && !cart) return <LoadError error={error} onRetry={() => refetch()} />
  if (!cart) return <Loading />
  if (!cart.items.length) {
    return (
      <Empty picture={<Bottle volume={19} className="h-40" />} title="Savat bo'sh" text="Katalogdan suv tanlang, u shu yerda ko'rinadi.">
        <LinkButton to="/">Katalogni ochish</LinkButton>
      </Empty>
    )
  }

  const goods = Number(cart.subtotal) - Number(cart.discount)
  const missing = Number(config?.min_order_amount ?? 0) - goods
  const toFree = Number(config?.free_delivery_threshold ?? 0) - goods
  const tooSmall = cart.issues.includes('MIN_ORDER_AMOUNT')
  return (
    <div className="space-y-4">
      <Title>Savat</Title>
      <Card className="py-1!"><ul>{cart.items.map((line) => <Line key={line.product.id} line={line} />)}</ul></Card>
      <Card>
        <div className={saving ? 'opacity-50' : ''} aria-busy={saving}>
          <Row label="Mahsulotlar" value={money(cart.subtotal)} />
          {Number(cart.discount) > 0 && <Row label="Chegirma" value={`−${money(cart.discount)}`} />}
          <Row label="Yetkazish" value={Number(cart.delivery_fee) ? money(cart.delivery_fee) : 'Bepul'} />
          <Row strong label="Jami" value={money(cart.total)} />
        </div>
        {!tooSmall && toFree > 0 && Number(cart.delivery_fee) > 0 && (
          <p className="mt-2 text-[15px] text-ok">Yana {money(toFree)}lik mahsulot qo'shsangiz, yetkazish bepul.</p>
        )}
      </Card>
      {tooSmall && missing > 0 && <Notice>Eng kam buyurtma {money(config!.min_order_amount)}. Yana {money(missing)}lik mahsulot qo'shing.</Notice>}
      {cart.is_valid && !saving
        ? <LinkButton to="/checkout">Rasmiylashtirish</LinkButton>
        : <Button disabled={!saving} busy={saving}>Rasmiylashtirish</Button>}
    </div>
  )
}
