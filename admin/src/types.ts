export type Role = 'CUSTOMER' | 'COURIER' | 'OPERATOR' | 'ADMIN' | 'SUPERADMIN'

export interface User {
  id: string
  phone: string
  full_name: string
  role: Role
  is_active: boolean
  date_joined: string
  last_login: string | null
}

export interface Paginated<T> {
  count: number
  page: number
  page_size: number
  next: string | null
  previous: string | null
  results: T[]
}

export type OrderStatus =
  | 'PENDING_PAYMENT' | 'CONFIRMED' | 'PREPARING' | 'READY_FOR_DISPATCH' | 'ASSIGNED' | 'ACCEPTED'
  | 'PICKED_UP' | 'ON_THE_WAY' | 'DELIVERED' | 'CANCELLED' | 'FAILED_DELIVERY' | 'RETURNED'

export interface OrderListItem {
  id: string
  order_number: string
  status: OrderStatus
  customer: string
  customer_name: string
  customer_phone: string
  courier: string | null
  courier_name: string | null
  payment_method: 'CASH' | 'CLICK'
  payment_status: string
  total_amount: string
  currency: string
  is_flagged: boolean
  delivery_review: string
  created_at: string
  delivered_at: string | null
}

export interface LatLng { latitude: number; longitude: number }

export interface DeliveryProof {
  id: string
  order: string
  order_number: string
  courier: string
  courier_name: string
  /** Position and distance are empty when the location check is switched off. */
  captured_latitude: number | null
  captured_longitude: number | null
  destination_latitude: number
  destination_longitude: number
  gps_accuracy: number | null
  captured_at: string
  server_received_at: string
  distance_m: number | null
  result: 'NOT_CHECKED' | 'VERIFIED' | 'WARNING' | 'CRITICAL' | 'LOW_ACCURACY'
  review_status: 'NOT_REQUIRED' | 'PENDING' | 'APPROVED' | 'REJECTED'
  review_comment: string
  courier_note: string
  photo_url: string | null
}

export interface Rating {
  id: string
  order: string
  order_number: string
  customer_name: string
  courier: string
  courier_name: string
  stars: number
  comment: string
  created_at: string
}

export interface PaymentEvent { id: number; event: string; previous_status: string; new_status: string; data: Record<string, unknown>; created_at: string }

export interface Payment {
  id: string
  order: string
  order_number: string
  method: 'CASH' | 'CLICK'
  status: string
  amount: string
  currency: string
  external_service_id: string
  provider_order_id: string | null
  paid_at: string | null
  collected_by_name?: string | null
  collected_amount: string | null
  customer?: string
  customer_name?: string
  refunded_at: string | null
  failure_reason: string
  customer_phone?: string
  events?: PaymentEvent[]
  created_at: string
}

export interface OrderDetail extends OrderListItem {
  subtotal: string
  discount: string
  delivery_fee: string
  total_volume_liters: string
  delivery_address: { full_address: string; entrance?: string; floor?: string; apartment?: string; instructions?: string; title?: string }
  destination: LatLng
  checkout_distance_m: number | null
  address_confirmed_at: string
  notes: string
  warehouse_name: string | null
  items: { id: number; product_name: string; sku: string; volume_liters: string; unit_price: string; quantity: number; total_price: string }[]
  history: { previous_status: string; new_status: string; actor_role: string; comment: string; created_at: string }[]
  payments: Payment[]
  delivery_proofs: DeliveryProof[]
  offers: { id: string; courier_name: string; kind: string; status: string; is_batch: boolean; distance_m: number | null; created_at: string; reject_reason: string }[]
  cancel_reason: string
  failure_reason: string
  dispatch_attempts: number
  customer_balance: string
  customer_notes: CustomerNote[]
}

export interface Courier {
  id: string
  profile_id: string
  full_name: string
  phone: string
  is_active: boolean
  is_authorized: boolean
  working_since: string | null
  vehicle_type: string
  vehicle_capacity_liters: number | null
  max_active_orders: number | null
  is_online: boolean
  last_online_at: string | null
  last_location: LatLng | null
  last_location_at: string | null
  total_delivered: number
  total_failed: number
  total_cancelled: number
  average_delivery_seconds: number | null
  active_orders?: number
}

export interface Category { id: string; name: string; slug: string; description: string; image: string | null; sort_order: number; is_active: boolean; product_count?: number }

export interface Product {
  id: string
  name: string
  slug: string
  description: string
  category: string
  category_name: string
  volume_liters: string
  weight_kg: string | null
  price: string
  discount_price: string | null
  image: string | null
  images: { id: string; image: string }[]
  sku: string
  is_active: boolean
  is_featured: boolean
  sort_order: number
  available_quantity: number
}

export interface Warehouse { id: string; name: string; code: string; address: string; latitude: number; longitude: number; phone: string; is_active: boolean; requires_pickup: boolean }

export interface Stock { id: string; warehouse: string; warehouse_name: string; product: string; product_name: string; product_sku: string; quantity: number; reserved: number; available: number; low_stock_threshold: number | null; is_low: boolean }

export interface StockMovement { id: number; product_name: string; warehouse_name: string; movement_type: string; quantity_delta: number; reserved_delta: number; quantity_after: number; reserved_after: number; order_number: string | null; actor_name: string | null; note: string; created_at: string }

export interface ConversationSummary {
  id: string
  subject: string
  topic: string
  status: 'OPEN' | 'ASSIGNED' | 'RESOLVED' | 'CLOSED'
  requester: { id: string; full_name: string; phone: string; role: Role }
  assigned_operator: { id: string; full_name: string } | null
  order_id: string | null
  order_number: string | null
  last_message_at: string | null
  last_message_preview: string
  operator_unread: number
  requester_unread: number
  created_at: string
}

export interface ChatMessage {
  id: number
  conversation_id: string
  sender_id: string | null
  sender_role: string
  sender_name: string
  kind: 'TEXT' | 'IMAGE' | 'SYSTEM'
  body: string
  has_attachment: boolean
  client_id: string
  created_at: string
}

export interface LiveCourier { courier_id: string; full_name: string; phone: string; active_orders: number; availability: 'AVAILABLE' | 'BUSY'; location: (LatLng & { accuracy?: number | null; recorded_at?: string }) | null; location_stale: boolean }
export interface LiveOrder { order_id: string; order_number: string; status: OrderStatus; destination: LatLng; courier_id: string | null; courier_name: string | null; total_amount: string; is_flagged: boolean }

export interface CustomerRow { id: string; phone: string; full_name: string; is_active: boolean; date_joined: string; last_login: string | null; order_count: number; total_spent: string; balance: string }
export interface CustomerNote { id: string; text: string; courier_name: string; order_id: string; order_number: string; created_at: string }
export interface BalanceEntry { id: string; kind: 'ORDER' | 'REFUND' | 'MANUAL'; amount: string; order: string | null; order_number: string | null; actor_name: string | null; comment: string; created_at: string }
export interface BalanceSummary { debt: string; credit: string; debtors: number; creditors: number }
export interface Address { id: string; title: string; label: string; full_address: string; entrance: string; floor: string; apartment: string; instructions: string; latitude: number; longitude: number; is_default: boolean }
export interface CustomerDetail extends CustomerRow { addresses: Address[]; courier_notes: CustomerNote[] }
export interface Shift { id: string; started_at: string; ended_at: string | null; end_reason: string; duration_seconds: number | null }
export interface CourierStats {
  delivered: number; failed: number; active: number; cash_collected: string; delivered_value: string; delivery_fees: string
  offers_accepted: number; offers_rejected: number; offers_expired: number; lifetime_delivered: number
  [key: string]: unknown
}
export interface StaffUser { id: string; phone: string; full_name: string; role: Role; is_active: boolean; date_joined: string; last_login: string | null }
export interface Advertisement {
  id: string; title: string; description: string; image: string | null; target_type: string; target_value: string
  starts_at: string | null; ends_at: string | null; audience: string; selected_users: string[]; is_active: boolean; priority: number
  impressions: number; clicks: number; created_at: string
}
export interface Broadcast {
  id: string; title: string; message: string; image: string | null; deep_link: string; audience: string; selected_users: string[]
  scheduled_at: string | null; status: string; recipient_count: number; attempt_count: number; success_count: number; failure_count: number
  started_at: string | null; finished_at: string | null; created_at: string
}
export interface AuditEntry { id: number; actor: string | null; actor_name: string | null; actor_role: string; action: string; target_type: string; target_id: string; metadata: Record<string, unknown>; ip_address: string | null; request_id: string; created_at: string }
