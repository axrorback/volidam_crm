import type { OrderStatus } from '../api/types'
import type { CourierOrder } from './types'

export const TASK_TEXT: Partial<Record<OrderStatus, string>> = {
  ASSIGNED: 'Javobingiz kutilmoqda',
  ACCEPTED: 'Yukni ombordan oling',
  PICKED_UP: "Yo'lga chiqing",
  ON_THE_WAY: 'Mijozga yetkazing',
  DELIVERED: 'Yetkazildi',
  FAILED_DELIVERY: 'Yetkazilmadi. Suvni omborga qaytaring',
  RETURNED: 'Omborga qaytarildi',
  CANCELLED: 'Bekor qilindi',
}

export const taskText = (order: CourierOrder) =>
  order.delivery_review === 'PENDING' ? 'Administrator tekshiryapti' : (TASK_TEXT[order.status] ?? order.status)

/** The three stages a courier goes through, for the progress bar. */
export const STAGES: { label: string; status: OrderStatus }[] = [
  { label: 'Olish', status: 'ACCEPTED' },
  { label: "Yo'l", status: 'PICKED_UP' },
  { label: 'Yetkazish', status: 'ON_THE_WAY' },
]

export const FAIL_REASONS = [
  ['CUSTOMER_NO_ANSWER', 'Mijoz javob bermadi'],
  ['CUSTOMER_NOT_FOUND', 'Mijoz topilmadi'],
  ['CUSTOMER_REFUSED', 'Mijoz rad etdi'],
  ['ADDRESS_INCORRECT', "Manzil noto'g'ri"],
  ['OTHER', 'Boshqa sabab'],
] as const

export const cashDue = (order: Pick<CourierOrder, 'payment_method' | 'payment_status'>) =>
  order.payment_method === 'CASH' && order.payment_status !== 'PAID'

/** The customer's balance once this much cash is taken: below zero is a debt. */
export const balanceAfter = (order: Pick<CourierOrder, 'settlement' | 'total_amount'>, cash: string | number) =>
  Number(order.settlement.balance ?? 0) + Number(cash) - Number(order.total_amount)

/** Where to drive now: first the warehouse, then the customer. */
export function target(order: CourierOrder) {
  const toWarehouse = (order.status === 'ACCEPTED' || order.status === 'ASSIGNED') && order.warehouse?.requires_pickup
  return toWarehouse
    ? { ...order.warehouse!, title: order.warehouse!.name }
    : { ...order.destination, id: order.id, title: order.delivery_address.full_address }
}

export const routeUrl = (p: { latitude: number; longitude: number }) =>
  `https://yandex.uz/maps/?rtext=~${p.latitude},${p.longitude}&rtt=auto`

const EARTH_M = 6_371_000
const rad = (deg: number) => (deg * Math.PI) / 180

export function distanceM(a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }): number {
  const h = Math.sin(rad(b.latitude - a.latitude) / 2) ** 2
    + Math.cos(rad(a.latitude)) * Math.cos(rad(b.latitude)) * Math.sin(rad(b.longitude - a.longitude) / 2) ** 2
  return 2 * EARTH_M * Math.asin(Math.sqrt(h))
}

export const distanceText = (m: number) => (m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1)} km`)

export function durationText(ms: number): string {
  const minutes = Math.max(0, Math.floor(ms / 60_000))
  const hours = Math.floor(minutes / 60)
  return hours ? `${hours} soat ${minutes % 60} daqiqa` : `${minutes} daqiqa`
}
