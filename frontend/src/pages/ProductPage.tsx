import { useParams } from 'react-router-dom'

import { useCart, useProduct } from '../api/queries'
import { ProductPicture } from '../components/Bottle'
import { BuyControl } from '../components/BuyControl'
import { LinkButton } from '../components/LinkButton'
import { BottomBar, LoadError, Loading } from '../components/ui'
import { litres, money } from '../lib/format'

const LOW_STOCK = 10

export function ProductPage() {
  const { id = '' } = useParams()
  const { data: product, error, refetch } = useProduct(id)
  const { data: cart } = useCart()
  if (error) return <LoadError error={error} onRetry={() => refetch()} />
  if (!product) return <Loading />

  const photos = [product.image, ...product.images.map((i) => i.image)].filter((src): src is string => Boolean(src))
  return (
    <div className="flex min-h-[calc(100dvh-1rem)] flex-col">
      <div className="-mx-4 -mt-4 bg-tint py-6">
        {photos.length > 1 ? (
          <div className="no-scrollbar flex snap-x snap-mandatory overflow-x-auto">
            {photos.map((src) => <img key={src} src={src} alt={product.name} className="h-72 w-full shrink-0 snap-center object-contain" />)}
          </div>
        ) : (
          <ProductPicture image={photos[0] ?? null} volume={product.volume_liters} name={product.name} className="mx-auto h-72 w-full" />
        )}
      </div>
      <div className="flex-1 pt-5">
        <p className="text-muted">{product.category.name}</p>
        <h1 className="mt-0.5 text-[26px] leading-tight font-bold">{product.name}, {litres(product.volume_liters)}</h1>
        <p className="mt-3 flex flex-wrap items-baseline gap-x-3">
          <b className="text-2xl tabular-nums">{money(product.effective_price)}</b>
          {product.discount_percent && (
            <><s className="text-muted tabular-nums">{money(product.price)}</s><span className="font-semibold text-bad">−{product.discount_percent}%</span></>
          )}
        </p>
        {product.is_available && product.available_quantity <= LOW_STOCK && (
          <p className="mt-2 text-warn">Omborda {product.available_quantity} dona qoldi</p>
        )}
        {product.description && <p className="mt-4 leading-relaxed whitespace-pre-line">{product.description}</p>}
      </div>
      <BottomBar>
        <div className="grid auto-cols-fr grid-flow-col gap-3">
          <BuyControl product={product} />
          {Boolean(cart?.item_count) && <LinkButton to="/cart" variant="soft" className="min-h-11 rounded-xl">Savatni ochish</LinkButton>}
        </div>
      </BottomBar>
    </div>
  )
}
