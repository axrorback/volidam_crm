import { Bell, ChartNoAxesColumn, Truck } from 'lucide-react'
import { Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import { TabShell } from '../components/Shell'
import { SignIn } from '../components/SignIn'
import { Loading } from '../components/ui'
import { OfferPill } from './Offers'
import { Deliver } from './pages/Deliver'
import { Messages } from './pages/Messages'
import { OrderPage } from './pages/OrderPage'
import { Results } from './pages/Results'
import { Work } from './pages/Work'
import { useLive } from './live'
import { useUnread } from './queries'
import { useCourierLive } from './useCourierLive'

const OUTSIDE = { title: "Kuryer ilovasi Telegram'da ishlaydi", text: 'Volidam kuryer botini oching va «Ilova» tugmasini bosing.' }
const NOT_COURIER = { title: "Ruxsat yo'q", text: "Bu raqam kuryerlar ro'yxatida yo'q. Administratorga murojaat qiling." }
const REFUSED = {
  TELEGRAM_NOT_LINKED: { title: 'Avval botga kiring', text: 'Botga qaytib, /start ni bosing va telefon raqamingizni ulashing.' },
  COURIER_NOT_AUTHORIZED: NOT_COURIER,
}

function Shell() {
  useCourierLive()
  const { data: unread } = useUnread()
  const offline = useLive((s) => s.offline)
  return (
    <TabShell
      tabs={[
        { to: '/', label: 'Ish', icon: Truck },
        { to: '/results', label: 'Natijalar', icon: ChartNoAxesColumn },
        { to: '/messages', label: 'Xabarlar', icon: Bell, badge: unread },
      ]}
      top={(
        <>
          {offline && <p role="status" className="mb-3 rounded-xl bg-warn-tint px-3.5 py-2 text-[15px] text-warn">Aloqa uzildi, qayta ulanmoqda</p>}
          <OfferPill />
        </>
      )}
    />
  )
}

export function App() {
  return (
    <SignIn outside={OUTSIDE} refused={REFUSED}>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Work />} />
            <Route path="results" element={<Results />} />
            <Route path="messages" element={<Messages />} />
            <Route path="orders/:id" element={<OrderPage />} />
            <Route path="orders/:id/deliver" element={<Deliver />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </Suspense>
    </SignIn>
  )
}
