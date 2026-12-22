import type { Address, Order, OrderStatus, PaymentMethod, PaymentStatus } from '../api/types'

export const STATUS_TEXT: Record<OrderStatus, string> = {
  PENDING_PAYMENT: "To'lov kutilmoqda",
  CONFIRMED: 'Qabul qilindi',
  PREPARING: 'Tayyorlanmoqda',
  READY_FOR_DISPATCH: 'Kuryer qidirilmoqda',
  ASSIGNED: 'Kuryer tanlandi',
  ACCEPTED: 'Kuryer qabul qildi',
  PICKED_UP: 'Kuryer yukni oldi',
  ON_THE_WAY: "Yo'lda",
  DELIVERED: 'Yetkazildi',
  CANCELLED: 'Bekor qilindi',
  FAILED_DELIVERY: "Yetkazib bo'lmadi",
  RETURNED: 'Qaytarildi',
}

export const METHOD_TEXT: Record<PaymentMethod, string> = { CASH: 'Naqd, yetkazilganda', CLICK: 'Click' }

export const PAYMENT_TEXT: Record<PaymentStatus, string> = {
  UNPAID: "To'lanmagan",
  PENDING: 'Tasdiq kutilmoqda',
  PAID: "To'langan",
  FAILED: "To'lov o'tmadi",
  CANCELLED: 'Bekor qilingan',
  REFUND_PENDING: 'Pul qaytarilmoqda',
  REFUNDED: 'Pul qaytarilgan',
}

export const CANCELLABLE: OrderStatus[] = ['PENDING_PAYMENT', 'CONFIRMED', 'PREPARING', 'READY_FOR_DISPATCH', 'ASSIGNED']

/** The customer's view of progress: several internal statuses make one step. */
const STEPS: { label: string; statuses: OrderStatus[] }[] = [
  { label: 'Qabul qilindi', statuses: ['CONFIRMED'] },
  { label: 'Tayyorlanmoqda', statuses: ['PREPARING', 'READY_FOR_DISPATCH', 'ASSIGNED'] },
  { label: 'Kuryer biriktirildi', statuses: ['ACCEPTED', 'PICKED_UP'] },
  { label: "Yo'lda", statuses: ['ON_THE_WAY'] },
  { label: 'Yetkazildi', statuses: ['DELIVERED'] },
]

export type Step = { label: string; state: 'done' | 'current' | 'next'; at: string | null }

export function steps(order: Pick<Order, 'status' | 'history'>): Step[] {
  const current = STEPS.findIndex((step) => step.statuses.includes(order.status))
  return STEPS.map(({ label, statuses }, index) => {
    const reached = index <= current
    return {
      label,
      state: index < current || order.status === 'DELIVERED' ? 'done' : index === current ? 'current' : 'next',
      at: reached ? (order.history.find((h) => statuses.includes(h.new_status))?.created_at ?? null) : null,
    }
  })
}

const TITLES = { HOME: 'Uy', WORK: 'Ish', OTHER: 'Boshqa manzil' }

export const addressTitle = (a: Pick<Address, 'title' | 'label'>) => a.label || TITLES[a.title]

export function addressLine(a: Pick<Address, 'full_address' | 'entrance' | 'floor' | 'apartment'>): string {
  return [
    a.full_address,
    a.entrance && `${a.entrance}-kirish`,
    a.floor && `${a.floor}-qavat`,
    a.apartment && `${a.apartment}-xonadon`,
  ].filter(Boolean).join(', ')
}
