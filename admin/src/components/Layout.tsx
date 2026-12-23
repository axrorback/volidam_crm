import { useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import {
  Banknote, BarChart3, Bell, Boxes, ClipboardList, CreditCard, Headset, LayoutDashboard, LogOut, Map, Megaphone,
  Package, ScrollText, Settings, ShieldCheck, Star, Truck, UserCog, Users,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api, http } from '../lib/api'
import { isAdmin, useAuth } from '../lib/auth'
import { formatDateTime } from '../lib/format'
import { useSocket } from '../lib/ws'

const NAV = [
  { to: '/', label: 'Boshqaruv paneli', icon: LayoutDashboard, admin: true },
  { to: '/live', label: 'Jonli xarita', icon: Map, admin: true },
  { to: '/orders', label: 'Buyurtmalar', icon: ClipboardList, admin: false },
  { to: '/support', label: "Qo'llab-quvvatlash", icon: Headset, admin: false },
  { to: '/couriers', label: 'Kuryerlar', icon: Truck, admin: true },
  { to: '/customers', label: 'Mijozlar', icon: Users, admin: false },
  { to: '/products', label: 'Mahsulotlar', icon: Package, admin: true },
  { to: '/inventory', label: 'Ombor', icon: Boxes, admin: true },
  { to: '/payments', label: "To'lovlar", icon: CreditCard, admin: true },
  { to: '/cash', label: 'Naqd va qarzlar', icon: Banknote, admin: true },
  { to: '/delivery-proofs', label: 'Yetkazish isboti', icon: ShieldCheck, admin: true },
  { to: '/ratings', label: 'Baholar', icon: Star, admin: true },
  { to: '/marketing', label: 'Reklama va xabarlar', icon: Megaphone, admin: true },
  { to: '/analytics', label: 'Analitika', icon: BarChart3, admin: true },
  { to: '/staff', label: 'Xodimlar', icon: UserCog, admin: true },
  { to: '/settings', label: 'Sozlamalar', icon: Settings, admin: true },
  { to: '/audit', label: 'Audit jurnali', icon: ScrollText, admin: true },
]

interface Notif { id: string; title: string; body: string; created_at: string; is_read: boolean }

function NotificationBell() {
  const [open, setOpen] = useState(false)
  const qc = useQueryClient()
  const count = useQuery({ queryKey: ['notif-count'], queryFn: () => api.get<{ unread: number }>('/notifications/unread-count/'), refetchInterval: 60000 })
  const list = useQuery({ queryKey: ['notif-list'], queryFn: () => api.get<{ results: Notif[] }>('/notifications/', { page_size: 15 }), enabled: open })
  useSocket('/ws/notifications/', () => {
    qc.invalidateQueries({ queryKey: ['notif-count'] })
    qc.invalidateQueries({ queryKey: ['notif-list'] })
  })
  const readAll = async () => {
    await api.post('/notifications/read-all/')
    qc.invalidateQueries({ queryKey: ['notif-count'] })
    qc.invalidateQueries({ queryKey: ['notif-list'] })
  }
  return (
    <div className="relative">
      <button onClick={() => setOpen((v) => !v)} className="relative rounded p-1.5 text-slate-600 hover:bg-slate-100" aria-label="Bildirishnomalar">
        <Bell className="h-5 w-5" />
        {!!count.data?.unread && <span className="absolute -right-0.5 -top-0.5 rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">{count.data.unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-[1100] mt-2 w-96 rounded-lg border bg-white shadow-lg">
          <div className="flex items-center justify-between border-b px-3 py-2 text-sm font-semibold">
            Bildirishnomalar
            <button className="text-xs font-normal text-sky-600" onClick={readAll}>Barchasini o'qilgan</button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {(list.data?.results ?? []).map((n) => (
              <div key={n.id} className={clsx('border-b px-3 py-2 text-sm last:border-0', !n.is_read && 'bg-sky-50')}>
                <div className="font-medium">{n.title}</div>
                <div className="text-slate-600">{n.body}</div>
                <div className="text-xs text-slate-400">{formatDateTime(n.created_at)}</div>
              </div>
            ))}
            {list.data && !list.data.results.length && <div className="p-4 text-center text-sm text-slate-400">Bo'sh</div>}
          </div>
        </div>
      )}
    </div>
  )
}

export function Layout() {
  const { user, refreshToken, clear } = useAuth()
  const navigate = useNavigate()
  const admin = isAdmin(user)
  const logout = async () => {
    try {
      if (refreshToken) await http.post('/auth/logout/', { refresh: refreshToken })
    } finally {
      clear()
      navigate('/login')
    }
  }
  return (
    <div className="flex h-full">
      <aside className="flex w-60 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="flex items-center gap-2 px-4 py-4 text-lg font-bold text-sky-700">
          <span className="inline-block h-6 w-6 rounded-full bg-sky-600" /> Volidam
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-4">
          {NAV.filter((n) => admin || !n.admin).map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.to === '/'}
              className={({ isActive }) => clsx('flex items-center gap-2.5 rounded-md px-3 py-2 text-sm', isActive ? 'bg-sky-50 font-medium text-sky-700' : 'text-slate-600 hover:bg-slate-50')}
            >
              <n.icon className="h-4 w-4" /> {n.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-end gap-3 border-b border-slate-200 bg-white px-6 py-2">
          <NotificationBell />
          <div className="text-right text-sm">
            <div className="font-medium">{user?.full_name}</div>
            <div className="text-xs text-slate-500">{user?.role}</div>
          </div>
          <button onClick={logout} className="rounded p-1.5 text-slate-600 hover:bg-slate-100" aria-label="Chiqish">
            <LogOut className="h-5 w-5" />
          </button>
        </header>
        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
