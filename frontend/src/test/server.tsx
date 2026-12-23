import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'

import { createQueryClient } from '../api/queries'
import type { Address, Cart, Config, Order, Product } from '../api/types'
import { App } from '../App'
import { ToastProvider } from '../components/Toast'

export const product: Product = {
  id: 'p1', name: 'Volidam suvi', description: "Tog' suvi", category: { id: 'c1', name: 'Suv', slug: 'suv', image: null },
  volume_liters: '19.00', price: '15000.00', effective_price: '15000.00', discount_percent: null, image: null, images: [],
  available_quantity: 50, is_available: true,
}

export const address: Address = {
  id: 'a1', title: 'HOME', label: '', full_address: 'Chilonzor 9', entrance: '2', floor: '', apartment: '14', instructions: '',
  latitude: 41.3, longitude: 69.2, is_default: true,
}

export function makeOrder(overrides: Partial<Order> = {}): Order {
  return {
    id: 'o1', order_number: 'VLDM-26-001', status: 'CONFIRMED', payment_method: 'CASH', payment_status: 'UNPAID',
    subtotal: '30000.00', discount: '0.00', delivery_fee: '10000.00', total_amount: '40000.00', item_count: 2,
    created_at: '2026-12-22T09:05:00Z', delivery_address: address, notes: '', courier: null, cancel_reason: '', rating: null, payment: null,
    items: [{ id: 'i1', product: 'p1', product_name: 'Volidam suvi', volume_liters: '19.00', quantity: 2, total_price: '30000.00' }],
    history: [{ new_status: 'CONFIRMED', created_at: '2026-12-22T09:05:00Z' }],
    ...overrides,
  }
}

type Failure = { status: number; code: string }
type Call = { method: string; path: string; body: any; headers: Record<string, string> }

/** Small in-memory backend with the same envelope and paths as the real one. */
export class FakeServer {
  quantity = 0
  addresses = [address]
  orders: Order[] = []
  config: Config = {
    delivery_fee: '10000.00', free_delivery_threshold: '100000.00', min_order_amount: '0.00',
    payment_methods: ['CASH', 'CLICK'], support_phone: '', delivery_photo_required: false, delivery_location_required: false,
  }
  balance = '0.00'
  click: { payment_url: string } | { error: string } = { payment_url: 'https://pay.example/1' }
  calls: Call[] = []
  /** Next failures by "METHOD /path". A network failure has status 0. */
  failures = new Map<string, Failure>()

  cart(): Cart {
    const subtotal = this.quantity * 15000
    const fee = subtotal ? 10000 : 0
    return {
      items: this.quantity ? [{
        id: 'l1', product, quantity: this.quantity, unit_price: '15000.00', original_unit_price: '15000.00',
        line_total: String(subtotal), available_quantity: 50, issues: [],
      }] : [],
      item_count: this.quantity, subtotal: String(subtotal), discount: '0', delivery_fee: String(fee), total: String(subtotal + fee),
      is_valid: this.quantity > 0, issues: [],
    }
  }

  private page<T>(results: T[]) {
    return { count: results.length, page: 1, next: null, results }
  }

  private route({ method, path, body }: Call): unknown {
    switch (`${method} ${path}`) {
      case 'POST /auth/telegram/':
      case 'POST /auth/refresh/': return { access: 'access', refresh: 'refresh' }
      case 'GET /config/': return this.config
      case 'GET /customers/me/': return { id: 'u1', full_name: 'Ali', balance: this.balance }
      case 'GET /catalog/home/': return { banners: [], categories: [product.category] }
      case 'GET /catalog/products/': return this.page([product])
      case 'GET /catalog/products/p1/': return product
      case 'GET /cart/': return this.cart()
      case 'PUT /cart/products/p1/':
        this.quantity = body.quantity
        return this.cart()
      case 'GET /addresses/': return this.addresses
      case 'GET /orders/': return this.page(this.orders)
      case 'POST /orders/checkout/': {
        const click = body.payment_method === 'CLICK'
        const order = makeOrder({
          payment_method: body.payment_method,
          status: click ? 'PENDING_PAYMENT' : 'CONFIRMED',
          payment_status: click ? 'PENDING' : 'UNPAID',
          history: [],
        })
        this.orders = [order]
        this.quantity = 0
        return click ? { ...order, click: this.click } : order
      }
      case 'GET /orders/o1/': return this.orders[0]
      case 'POST /orders/o1/cancel/':
        this.orders = [{ ...this.orders[0], status: 'CANCELLED', cancel_reason: body.reason }]
        return this.orders[0]
      case 'POST /orders/o1/rating/':
        this.orders = [{ ...this.orders[0], rating: { comment: '', ...this.orders[0].rating, ...body } }]
        return {}
      default: throw new Error(`No fake route for ${method} ${path}`)
    }
  }

  fetch = async (url: string, init: RequestInit = {}) => {
    const call: Call = {
      method: init.method ?? 'GET',
      path: url.replace('/api/v1', '').split('?')[0],
      body: init.body ? JSON.parse(String(init.body)) : undefined,
      headers: init.headers as Record<string, string>,
    }
    this.calls.push(call)
    const name = `${call.method} ${call.path}`
    const failure = this.failures.get(name)
    if (failure) {
      this.failures.delete(name)
      if (!failure.status) throw new TypeError('Failed to fetch')
      return Response.json({ success: false, error: { code: failure.code, message: '' } }, { status: failure.status })
    }
    return Response.json({ success: true, data: this.route(call), message: '' })
  }

  sent(name: string) {
    return this.calls.filter((call) => `${call.method} ${call.path}` === name)
  }
}

export function openApp(path = '/', { server = new FakeServer(), initData = 'signed' } = {}) {
  return { ...renderApp(<App />, path, server.fetch, initData), server }
}

/** Renders either Mini App inside a fake Telegram. */
export function renderApp(app: ReactNode, path: string, fetch: typeof FakeServer.prototype.fetch, initData = 'signed') {
  vi.stubGlobal('fetch', fetch)
  const openLink = vi.fn<(url: string) => void>()
  window.Telegram = {
    WebApp: {
      initData, colorScheme: 'light', ready() {}, expand() {}, close() {}, openLink, onEvent() {},
      isVersionAtLeast: () => true,
      BackButton: { show() {}, hide() {}, onClick() {}, offClick() {} },
      HapticFeedback: { impactOccurred() {}, notificationOccurred() {} },
    },
  }
  const view = render(
    <QueryClientProvider client={createQueryClient()}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>{app}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { ...view, openLink }
}
