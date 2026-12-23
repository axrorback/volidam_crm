import { useQuery } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import { ApiError, login } from './api/client'
import { Bottle } from './components/Bottle'
import { Shell } from './components/Shell'
import { Button, Empty, LoadError, Loading } from './components/ui'
import { initData, webApp } from './lib/telegram'
import { Addresses } from './pages/Addresses'
import { Cart } from './pages/Cart'
import { Catalog } from './pages/Catalog'
import { Checkout } from './pages/Checkout'
import { OrderDetail } from './pages/OrderDetail'
import { Orders } from './pages/Orders'
import { ProductPage } from './pages/ProductPage'

// The map library is only needed here, so it is not part of the first download.
const AddressForm = lazy(() => import('./pages/AddressForm'))

export function App() {
  const signedInWithTelegram = Boolean(initData())
  const session = useQuery({
    queryKey: ['session'],
    queryFn: async () => {
      await login()
      return true
    },
    enabled: signedInWithTelegram,
    staleTime: Infinity,
  })

  if (!signedInWithTelegram) {
    return (
      <Empty
        picture={<Bottle volume={19} className="h-40" />}
        title="Volidam Telegram'da ishlaydi"
        text="Suv buyurtma qilish uchun Volidam botini oching va «Buyurtma berish» tugmasini bosing."
      />
    )
  }
  if (session.isPending) return <Loading />
  if (session.error instanceof ApiError && session.error.code === 'TELEGRAM_NOT_LINKED') {
    return (
      <Empty
        picture={<Bottle volume={19} className="h-40" />}
        title="Avval ro'yxatdan o'ting"
        text="Botga qaytib, telefon raqamingizni yuboring. Bir daqiqa vaqt oladi."
      >
        <Button onClick={() => webApp()?.close()}>Botga qaytish</Button>
      </Empty>
    )
  }
  if (session.error) {
    return <div className="mx-auto max-w-md px-4"><LoadError error={session.error} onRetry={() => session.refetch()} /></div>
  }

  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Catalog />} />
          <Route path="products/:id" element={<ProductPage />} />
          <Route path="cart" element={<Cart />} />
          <Route path="checkout" element={<Checkout />} />
          <Route path="addresses" element={<Addresses />} />
          <Route path="addresses/new" element={<AddressForm />} />
          <Route path="addresses/:id" element={<AddressForm />} />
          <Route path="orders" element={<Orders />} />
          <Route path="orders/:id" element={<OrderDetail />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
