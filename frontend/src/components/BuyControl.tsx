import { Plus } from 'lucide-react'

import { useCart, useSetQuantity } from '../api/queries'
import type { Product } from '../api/types'
import { haptic } from '../lib/telegram'
import { useToastError } from './Toast'
import { Button, Stepper } from './ui'

export const MAX_QUANTITY = 100

/** "Add" until the product is in the cart, then a quantity stepper. */
export function BuyControl({ product }: { product: Product }) {
  const { data: cart, isPending } = useCart()
  const change = useSetQuantity()
  const toastError = useToastError()
  const quantity = cart?.items.find((line) => line.product.id === product.id)?.quantity ?? 0
  const set = (next: number) => change.mutate({ productId: product.id, quantity: next, product }, { onError: toastError })

  if (quantity > 0) {
    return <Stepper wide label={product.name} value={quantity} max={Math.min(product.available_quantity, MAX_QUANTITY)} onChange={set} />
  }
  if (!product.is_available) return <p className="grid min-h-11 place-items-center text-sm text-muted">Hozircha tugagan</p>
  return (
    <Button
      disabled={isPending}
      className="min-h-11 rounded-xl px-3"
      aria-label={`${product.name}: savatga qo'shish`}
      onClick={() => {
        haptic('tap')
        set(1)
      }}
    >
      <Plus className="size-5" aria-hidden /> Savatga
    </Button>
  )
}
