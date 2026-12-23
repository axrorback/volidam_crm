import { ChevronRight, MapPin, RotateCcw, Search } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useAddresses, useHome, useMe, useOrders, useProducts, useRepeatOrder } from '../api/queries'
import type { Banner, Product } from '../api/types'
import { ProductPicture } from '../components/Bottle'
import { BuyControl } from '../components/BuyControl'
import { useToast, useToastError } from '../components/Toast'
import { Button, LoadError, Loading } from '../components/ui'
import { dateTime, litres, money } from '../lib/format'
import { addressLine, addressTitle } from '../lib/orders'
import { haptic, openExternal } from '../lib/telegram'

function DeliverTo() {
  const { data } = useAddresses()
  const address = data?.find((a) => a.is_default) ?? data?.[0]
  if (!data) return <div className="h-11" />
  return (
    <Link to={address ? '/addresses' : '/addresses/new'} className="flex min-h-11 items-center gap-2.5">
      <MapPin className="size-5 shrink-0 text-water" aria-hidden />
      <span className="min-w-0 flex-1 truncate text-[15px]">
        {address ? <><b className="font-semibold">{addressTitle(address)}</b> <span className="text-muted">{addressLine(address)}</span></> : <b className="font-semibold">Yetkazish manzilini kiriting</b>}
      </span>
      <ChevronRight className="size-5 shrink-0 text-muted" aria-hidden />
    </Link>
  )
}

function BalanceCard() {
  const { data } = useMe()
  const balance = Number(data?.balance ?? 0)
  if (!balance) return null
  return (
    <section className="rounded-2xl bg-card p-4">
      <p className="flex justify-between gap-4 font-bold">
        <span>{balance < 0 ? 'Qarzingiz' : "Ortiqcha to'lovingiz"}</span>
        <span className={balance < 0 ? 'text-bad' : 'text-ok'}>{money(Math.abs(balance))}</span>
      </p>
      <p className="mt-0.5 text-[15px] text-muted">{balance < 0 ? "Keyingi naqd buyurtmada kuryerga qo'shib berasiz." : 'Keyingi naqd buyurtmada shuncha kam berasiz.'}</p>
    </section>
  )
}

/** Water is bought again and again, so the last order is one tap away. */
function RepeatLast() {
  const { data } = useOrders()
  const repeat = useRepeatOrder()
  const navigate = useNavigate()
  const toast = useToast()
  const toastError = useToastError()
  const last = data?.pages[0]?.results.find((order) => order.status === 'DELIVERED')
  if (!last) return null
  return (
    <section className="flex items-center gap-3 rounded-2xl bg-water p-4 text-on-water">
      <div className="min-w-0 flex-1">
        <h2 className="font-bold">Oxirgi buyurtmani takrorlash</h2>
        <p className="text-[15px] opacity-90">{last.item_count} ta mahsulot, {dateTime(last.created_at)}</p>
      </div>
      <Button
        variant="soft"
        className="w-auto! shrink-0"
        busy={repeat.isPending}
        aria-label="Oxirgi buyurtmani savatga qo'shish"
        onClick={() =>
          repeat.mutate(last.id, {
            onError: toastError,
            onSuccess: (missing) => {
              haptic('success')
              if (missing) toast(`${missing} ta mahsulot endi sotuvda yo'q. Qolganlari savatga qo'shildi.`)
              navigate('/cart')
            },
          })
        }
      >
        {!repeat.isPending && <RotateCcw className="size-5" aria-hidden />} Savatga
      </Button>
    </section>
  )
}

function Banners({ banners, onCategory }: { banners: Banner[]; onCategory: (id: string) => void }) {
  const navigate = useNavigate()
  const open = ({ target_type, target_value }: Banner) => {
    if (target_type === 'PRODUCT') navigate(`/products/${target_value}`)
    if (target_type === 'CATEGORY') onCategory(target_value)
    if (target_type === 'URL' && target_value.startsWith('https://')) openExternal(target_value)
  }
  if (!banners.length) return null
  return (
    <div className="no-scrollbar -mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4">
      {banners.map((banner) => (
        <button
          key={banner.id}
          type="button"
          onClick={() => open(banner)}
          className={`relative aspect-[5/2] shrink-0 snap-center overflow-hidden rounded-2xl bg-tint p-4 text-left ${banners.length > 1 ? 'w-[88%]' : 'w-full'}`}
        >
          {banner.image
            ? <img src={banner.image} alt={banner.title} className="absolute inset-0 size-full object-cover" />
            : <><b className="block text-lg leading-tight">{banner.title}</b><span className="mt-1 line-clamp-3 text-[15px]">{banner.description}</span></>}
        </button>
      ))}
    </div>
  )
}

function ProductCard({ product }: { product: Product }) {
  return (
    <li className="flex flex-col rounded-2xl bg-card p-3">
      <Link to={`/products/${product.id}`} className="flex flex-1 flex-col">
        <span className="relative">
          <ProductPicture image={product.image} volume={product.volume_liters} name={product.name} className={`mx-auto h-32 w-full ${product.is_available ? '' : 'opacity-45'}`} />
          {product.discount_percent && (
            <span className="absolute top-0 left-0 rounded-lg bg-bad px-1.5 py-0.5 text-sm font-bold text-card">−{product.discount_percent}%</span>
          )}
        </span>
        <span className="mt-2 line-clamp-2 text-[15px] leading-snug">{product.name}, {litres(product.volume_liters)}</span>
        <span className="mt-auto pt-1.5 pb-2.5">
          <b className="block">{money(product.effective_price)}</b>
          {product.discount_percent && <s className="block text-sm text-muted">{money(product.price)}</s>}
        </span>
      </Link>
      <BuyControl product={product} />
    </li>
  )
}

export function Catalog() {
  const [category, setCategory] = useState('')
  const [text, setText] = useState('')
  const search = useDeferredValue(text.trim())
  const home = useHome()
  const products = useProducts(category, search)
  const list = products.data?.pages.flatMap((page) => page.results) ?? []
  const categories = home.data?.categories ?? []

  return (
    <div className="space-y-4">
      <h1 className="sr-only">Katalog</h1>
      <DeliverTo />
      <BalanceCard />
      <RepeatLast />
      <Banners banners={home.data?.banners ?? []} onCategory={setCategory} />
      <label className="relative block">
        <span className="sr-only">Mahsulot qidirish</span>
        <Search className="absolute top-3.5 left-3.5 size-5 text-muted" aria-hidden />
        <input
          type="search"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Mahsulot qidirish"
          className="h-12 w-full rounded-2xl bg-card pr-3 pl-11 text-base placeholder:text-muted"
        />
      </label>
      {categories.length > 1 && (
        <div className="no-scrollbar -mx-4 flex gap-2 overflow-x-auto px-4" role="group" aria-label="Kategoriyalar">
          {[{ id: '', name: 'Hammasi' }, ...categories].map(({ id, name }) => (
            <button
              key={id}
              type="button"
              aria-pressed={category === id}
              onClick={() => setCategory(id)}
              className={`min-h-11 shrink-0 rounded-full px-4 text-[15px] font-medium ${category === id ? 'bg-ink text-page' : 'bg-card'}`}
            >
              {name}
            </button>
          ))}
        </div>
      )}
      {products.isPending && <Loading />}
      {products.error && !list.length && <LoadError error={products.error} onRetry={() => products.refetch()} />}
      {products.data && !list.length && (
        <p className="py-12 text-center text-muted">
          {search ? `«${search}» bo'yicha mahsulot topilmadi.` : "Bu yerda hali mahsulot yo'q."}
        </p>
      )}
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">{list.map((product) => <ProductCard key={product.id} product={product} />)}</ul>
      {products.hasNextPage && (
        <Button variant="soft" busy={products.isFetchingNextPage} onClick={() => products.fetchNextPage()}>Yana ko'rsatish</Button>
      )}
    </div>
  )
}
