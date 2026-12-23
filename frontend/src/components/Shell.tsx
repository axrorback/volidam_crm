import { Droplets, ReceiptText, ShoppingCart, type LucideIcon } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { useCart } from '../api/queries'
import { webApp } from '../lib/telegram'

export type Tab = { to: string; label: string; icon: LucideIcon; badge?: number }

/** Telegram's own back button replaces one drawn in the page. */
function useBackButton(visible: boolean) {
  const navigate = useNavigate()
  const { key } = useLocation()
  useEffect(() => {
    const button = webApp()?.initData ? webApp()?.BackButton : undefined
    if (!button) return
    // A page opened straight from a chat button has nothing behind it.
    const back = () => (key === 'default' ? navigate('/', { replace: true }) : navigate(-1))
    if (visible) button.show()
    else button.hide()
    button.onClick(back)
    return () => button.offClick(back)
  }, [visible, key, navigate])
}

/** Page frame with the bottom tabs. `top` stays above every page. */
export function TabShell({ tabs, top }: { tabs: Tab[]; top?: ReactNode }) {
  const { pathname } = useLocation()
  const isTab = tabs.some((tab) => tab.to === pathname)
  useBackButton(!isTab)
  useEffect(() => {
    void window.scrollTo(0, 0) // returns a promise in new browsers, which React would take for a cleanup
  }, [pathname])

  return (
    <div className={`mx-auto min-h-dvh max-w-xl px-4 pt-4 ${isTab ? 'pb-24' : ''}`}>
      {top}
      <Outlet />
      {isTab && (
        <nav aria-label="Asosiy" className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-card pb-[env(safe-area-inset-bottom)]">
          <div className="mx-auto grid max-w-xl grid-cols-3">
            {tabs.map(({ to, label, icon: Icon, badge }) => (
              <NavLink
                key={to}
                to={to}
                end
                className={({ isActive }) => `flex min-h-15 flex-col items-center justify-center gap-0.5 text-[13px] font-medium ${isActive ? 'text-water' : 'text-muted'}`}
              >
                <span className="relative">
                  <Icon className="size-6" aria-hidden />
                  {Boolean(badge) && (
                    <span className="absolute -top-1.5 -right-3 min-w-5 rounded-full bg-water px-1 text-center text-xs leading-5 font-bold text-on-water">
                      {badge}
                    </span>
                  )}
                </span>
                {label}
              </NavLink>
            ))}
          </div>
        </nav>
      )}
    </div>
  )
}

export function Shell() {
  const { data: cart } = useCart()
  return (
    <TabShell
      tabs={[
        { to: '/', label: 'Katalog', icon: Droplets },
        { to: '/cart', label: 'Savat', icon: ShoppingCart, badge: cart?.item_count },
        { to: '/orders', label: 'Buyurtmalar', icon: ReceiptText },
      ]}
    />
  )
}
