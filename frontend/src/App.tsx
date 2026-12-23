import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import { Shell } from './components/Shell'
import { SignIn } from './components/SignIn'
import { Loading } from './components/ui'
import { Addresses } from './pages/Addresses'
import { Cart } from './pages/Cart'
import { Catalog } from './pages/Catalog'
import { Checkout } from './pages/Checkout'
import { OrderDetail } from './pages/OrderDetail'
import { Orders } from './pages/Orders'
import { ProductPage } from './pages/ProductPage'

// The map library is only needed here, so it is not part of the first download.
const AddressForm = lazy(() => import('./pages/AddressForm'))

const OUTSIDE = {
  title: "Volidam Telegram'da ishlaydi",
  text: 'Suv buyurtma qilish uchun Volidam botini oching va «Buyurtma berish» tugmasini bosing.',
}
const REFUSED = {
  TELEGRAM_NOT_LINKED: { title: "Avval ro'yxatdan o'ting", text: 'Botga qaytib, telefon raqamingizni yuboring. Bir daqiqa vaqt oladi.' },
}

export function App() {
  return (
    <SignIn outside={OUTSIDE} refused={REFUSED}>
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
    </SignIn>
  )
}
