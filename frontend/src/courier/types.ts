import type { Address, OrderStatus, PaymentMethod, PaymentStatus } from '../api/types'
import type { Point } from '../components/Map'

export type Profile = {
  id: string
  full_name: string
  is_online: boolean
  last_online_at: string | null
  rating: string | null
  average_delivery_seconds: number | null
  active_orders: number
}

export type Offer = {
  offer_id: string
  kind: 'OFFER' | 'ASSIGNMENT'
  is_batch: boolean
  title: string
  orders: (Point & {
    order_id: string
    order_number: string
    address: string | null
    total_amount: string
    payment_method: PaymentMethod
    item_count: number
  })[]
  route_km: number | null
  estimated_minutes: number | null
  expires_at: string
}

export type CourierOrder = {
  id: string
  order_number: string
  status: OrderStatus
  /** The phone comes only while this courier is handling the order. */
  customer: { full_name: string; phone?: string }
  delivery_address: Pick<Address, 'full_address' | 'entrance' | 'floor' | 'apartment' | 'instructions'>
  destination: Point
  warehouse: (Point & { id: string; name: string; address: string; requires_pickup: boolean }) | null
  items: { product_name: string; volume_liters: string; quantity: number }[]
  total_amount: string
  payment_method: PaymentMethod
  payment_status: PaymentStatus
  notes: string
  delivery_review: 'NONE' | 'PENDING' | 'APPROVED' | 'REJECTED'
  delivered_at: string | null
  created_at: string
  /** `balance` (below zero is a debt) comes only while this courier is handling the order. `due` is what to ask for. */
  settlement: { collected: string | null; balance: string | null; due: string }
  /** What couriers wrote about this customer on earlier deliveries. */
  customer_notes: { id: string; text: string; courier_name: string; created_at: string }[]
  /** This order's own note. */
  courier_note: string
}

export type Statistics = { delivered: number; failed: number; cash_collected: string; offers_accepted: number; offers_rejected: number; offers_expired: number }

export type Notification = {
  id: string
  type: string
  title: string
  body: string
  data: { order_id?: string }
  is_read: boolean
  created_at: string
}

export type DeliveryResult = { order: CourierOrder; verification: { distance_m: number | null } }
