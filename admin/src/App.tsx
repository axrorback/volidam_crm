import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Spinner } from './components/ui'
import { api, refreshAccessToken } from './lib/api'
import { isAdmin, isStaff, useAuth } from './lib/auth'
import LoginPage from './pages/LoginPage'
import type { User } from './types'

const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage'))
const AuditPage = lazy(() => import('./pages/AuditPage'))
const CashPage = lazy(() => import('./pages/CashPage'))
const CourierDetailPage = lazy(() => import('./pages/CourierDetailPage'))
const CouriersPage = lazy(() => import('./pages/CouriersPage'))
const CustomerDetailPage = lazy(() => import('./pages/CustomerDetailPage'))
const CustomersPage = lazy(() => import('./pages/CustomersPage'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const DeliveryProofsPage = lazy(() => import('./pages/DeliveryProofsPage'))
const InventoryPage = lazy(() => import('./pages/InventoryPage'))
const LiveMapPage = lazy(() => import('./pages/LiveMapPage'))
const MarketingPage = lazy(() => import('./pages/MarketingPage'))
const OrderDetailPage = lazy(() => import('./pages/OrderDetailPage'))
const OrdersPage = lazy(() => import('./pages/OrdersPage'))
const PaymentsPage = lazy(() => import('./pages/PaymentsPage'))
const ProductsPage = lazy(() => import('./pages/ProductsPage'))
const RatingsPage = lazy(() => import('./pages/RatingsPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const StaffPage = lazy(() => import('./pages/StaffPage'))
const SupportPage = lazy(() => import('./pages/SupportPage'))

function useBootstrap() {
  const { refreshToken, accessToken, user, setUser, clear } = useAuth()
  const [ready, setReady] = useState(!refreshToken || !!user)
  useEffect(() => {
    if (ready) return
    ;(async () => {
      try {
        if (!accessToken) await refreshAccessToken()
        const me = await api.get<User>('/auth/me/')
        if (isStaff(me)) setUser(me)
        else clear()
      } catch {
        clear()
      } finally {
        setReady(true)
      }
    })()
  }, [ready, accessToken, setUser, clear])
  return ready
}

function RequireStaff({ children, adminOnly }: { children: ReactNode; adminOnly?: boolean }) {
  const user = useAuth((s) => s.user)
  const location = useLocation()
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (adminOnly && !isAdmin(user)) return <Navigate to="/support" replace />
  return <>{children}</>
}

export default function App() {
  const ready = useBootstrap()
  if (!ready) return <Spinner />
  const admin = (el: ReactNode) => <RequireStaff adminOnly>{el}</RequireStaff>
  return (
    <Suspense fallback={<Spinner />}>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireStaff><Layout /></RequireStaff>}>
        <Route index element={admin(<DashboardPage />)} />
        <Route path="live" element={admin(<LiveMapPage />)} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="orders/:id" element={<OrderDetailPage />} />
        <Route path="support" element={<SupportPage />} />
        <Route path="support/:id" element={<SupportPage />} />
        <Route path="customers" element={<CustomersPage />} />
        <Route path="customers/:id" element={<CustomerDetailPage />} />
        <Route path="couriers" element={admin(<CouriersPage />)} />
        <Route path="couriers/:id" element={admin(<CourierDetailPage />)} />
        <Route path="products" element={admin(<ProductsPage />)} />
        <Route path="inventory" element={admin(<InventoryPage />)} />
        <Route path="payments" element={admin(<PaymentsPage />)} />
        <Route path="cash" element={admin(<CashPage />)} />
        <Route path="delivery-proofs" element={admin(<DeliveryProofsPage />)} />
        <Route path="ratings" element={admin(<RatingsPage />)} />
        <Route path="marketing" element={admin(<MarketingPage />)} />
        <Route path="analytics" element={admin(<AnalyticsPage />)} />
        <Route path="staff" element={admin(<StaffPage />)} />
        <Route path="settings" element={admin(<SettingsPage />)} />
        <Route path="audit" element={admin(<AuditPage />)} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
    </Suspense>
  )
}
