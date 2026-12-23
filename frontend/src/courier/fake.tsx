import { vi } from 'vitest'

import { renderApp } from '../test/server'
import { App } from './App'
import { resetLive } from './live'
import type { CourierOrder, Notification, Offer } from './types'

export const HOME = { latitude: 41.31, longitude: 69.28 }

export function makeOffer(overrides: Partial<Offer> = {}): Offer {
  return {
    offer_id: 'f1', kind: 'OFFER', is_batch: false, title: 'Yangi buyurtma', route_km: 2.4, estimated_minutes: 11,
    expires_at: new Date(Date.now() + 45_000).toISOString(),
    orders: [{ ...HOME, order_id: 'o1', order_number: 'VLDM-26-001', address: 'Chilonzor 9', total_amount: '40000.00', payment_method: 'CASH', item_count: 2 }],
    ...overrides,
  }
}

export function makeCourierOrder(overrides: Partial<CourierOrder> = {}): CourierOrder {
  return {
    id: 'o1', order_number: 'VLDM-26-001', status: 'ACCEPTED', customer: { full_name: 'Ali', phone: '+998901112233' },
    delivery_address: { full_address: 'Chilonzor 9', entrance: '2', floor: '', apartment: '14', instructions: 'Domofon 14' },
    destination: HOME, warehouse: { id: 'w1', name: 'Asosiy ombor', address: 'Sergeli 1', requires_pickup: true, ...HOME },
    items: [{ product_name: 'Volidam suvi', volume_liters: '19.00', quantity: 2 }], total_amount: '40000.00', payment_method: 'CASH',
    payment_status: 'UNPAID', notes: '', delivery_review: 'NONE', delivered_at: null, created_at: '2026-12-23T09:05:00Z',
    settlement: { collected: null, balance: '0.00', due: '40000.00' }, customer_notes: [], courier_note: '', ...overrides,
  }
}

/** Stands in for the browser's WebSocket. Tests speak for the server through `FakeSocket.last`. */
export class FakeSocket {
  static readonly OPEN = 1
  static all: FakeSocket[] = []
  static get last() {
    return FakeSocket.all.at(-1)!
  }

  readyState = 0
  sent: { type: string; [key: string]: unknown }[] = []
  onopen: (() => void) | null = null
  onclose: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null

  readonly url: string
  readonly protocols: string[]

  constructor(url: string, protocols: string[]) {
    this.url = url
    this.protocols = protocols
    FakeSocket.all.push(this)
    queueMicrotask(() => {
      this.readyState = 1
      this.onopen?.()
    })
  }

  send(raw: string) {
    const message = JSON.parse(raw)
    this.sent.push(message)
    if (message.type === 'ping') this.emit('pong', { ts: Date.now() / 1000 })
    if (message.type === 'location.update') this.emit('location.ack', {})
  }

  emit(type: string, payload: unknown) {
    this.onmessage?.({ data: JSON.stringify({ type, payload }) })
  }

  close() {
    this.readyState = 3
    this.onclose?.()
  }
}

type Call = { name: string; body: any }

export class CourierServer {
  online = true
  offers: Offer[] = []
  orders: CourierOrder[] = []
  notifications: Notification[] = []
  unread = 0
  review = false
  /** Photo and location are not asked for unless an administrator switches them on. */
  strict = false
  calls: Call[] = []
  failures = new Map<string, { status: number; code: string }>()

  private change(patch: Partial<CourierOrder>) {
    this.orders = [{ ...this.orders[0], ...patch }]
    return this.orders[0]
  }

  private route(name: string): unknown {
    if (name === 'POST /courier/online/') this.online = true
    if (name === 'POST /courier/offline/') this.online = false
    const page = (results: unknown[]) => ({ count: results.length, page: 1, next: null, results })
    switch (name) {
      case 'POST /courier/online/':
      case 'POST /courier/offline/':
      case 'GET /courier/profile/':
        return {
          id: 'k1', full_name: 'Jasur Karimov', is_online: this.online, last_online_at: new Date(Date.now() - 95 * 60_000).toISOString(),
          rating: '4.80', average_delivery_seconds: 1500, active_orders: this.orders.length,
        }
      case 'POST /auth/telegram/':
      case 'POST /auth/refresh/': return { access: 'access', refresh: 'refresh' }
      case 'GET /config/': return { delivery_photo_required: this.strict, delivery_location_required: this.strict, support_phone: '', payment_methods: ['CASH'] }
      case 'GET /courier/offers/': return this.offers
      case 'POST /courier/offers/f1/accept/':
        this.offers = []
        this.orders = [makeCourierOrder()]
        return { orders: this.orders }
      case 'POST /courier/offers/f1/reject/':
        this.offers = []
        return {}
      case 'GET /courier/orders/': return page(this.orders)
      case 'GET /courier/orders/o1/': return this.orders[0]
      case 'POST /courier/orders/o1/pickup/': return this.change({ status: 'PICKED_UP' })
      case 'POST /courier/orders/o1/start/': return this.change({ status: 'ON_THE_WAY' })
      case 'POST /courier/orders/o1/fail/': return this.change({ status: 'FAILED_DELIVERY' })
      case 'POST /courier/orders/o1/release/':
        this.orders = []
        return {}
      case 'POST /courier/orders/o1/complete/':
        return { order: this.change(this.review ? { delivery_review: 'PENDING' } : { status: 'DELIVERED' }), verification: { distance_m: this.review ? 1240 : 12 } }
      case 'GET /courier/statistics/':
        return { delivered: 7, failed: 1, cash_collected: '280000.00', offers_accepted: 8, offers_rejected: 1, offers_expired: 2 }
      case 'GET /notifications/': return page(this.notifications)
      case 'GET /notifications/unread-count/': return { unread: this.unread }
      case 'POST /notifications/read-all/':
        this.unread = 0
        return { updated: 1 }
      default: throw new Error(`No fake route for ${name}`)
    }
  }

  fetch = async (url: string, init: RequestInit = {}) => {
    const name = `${init.method ?? 'GET'} ${url.replace('/api/v1', '').split('?')[0]}`
    const body = init.body instanceof FormData ? Object.fromEntries(init.body) : init.body && JSON.parse(String(init.body))
    this.calls.push({ name, body })
    const failure = this.failures.get(name)
    if (failure) return Response.json({ success: false, error: { code: failure.code, message: '' } }, { status: failure.status })
    return Response.json({ success: true, data: this.route(name) })
  }

  sent(name: string) {
    return this.calls.filter((call) => call.name === name)
  }
}

export function openCourierApp(path = '/', server = new CourierServer(), { gps = true, initData = 'signed' } = {}) {
  resetLive()
  FakeSocket.all = []
  vi.stubGlobal('WebSocket', FakeSocket)
  vi.stubGlobal('createImageBitmap', undefined) // jsdom has no canvas: the original photo is sent
  URL.createObjectURL = () => 'blob:photo'
  URL.revokeObjectURL = () => {}
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: {
      getCurrentPosition: (ok: (p: object) => void, fail: (e: Error) => void) =>
        gps ? ok({ coords: { ...HOME, accuracy: 8 } }) : fail(new Error('denied')),
    },
  })
  return { ...renderApp(<App />, path, server.fetch, initData), server }
}
