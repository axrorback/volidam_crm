export type Category = { id: string; name: string; slug: string; image: string | null }

export type Product = {
  id: string
  name: string
  description: string
  category: Category
  volume_liters: string
  price: string
  effective_price: string
  discount_percent: number | null
  image: string | null
  images: { id: string; image: string; alt_text: string }[]
  available_quantity: number
  is_available: boolean
}

export type Banner = {
  id: string
  title: string
  description: string
  image: string | null
  target_type: 'NONE' | 'URL' | 'SCREEN' | 'PRODUCT' | 'CATEGORY'
  target_value: string
}

export type HomeFeed = { banners: Banner[]; categories: Category[] }

export type Page<T> = { count: number; page: number; next: string | null; results: T[] }

export type CartLine = {
  id: string
  product: { id: string; name: string; volume_liters: string; image: string | null }
  quantity: number
  unit_price: string
  original_unit_price: string
  line_total: string
  available_quantity: number
  issues: ('PRODUCT_INACTIVE' | 'INSUFFICIENT_STOCK')[]
}

export type Cart = {
  items: CartLine[]
  item_count: number
  subtotal: string
  discount: string
  delivery_fee: string
  total: string
  is_valid: boolean
  issues: string[]
}

export type AddressTitle = 'HOME' | 'WORK' | 'OTHER'

export type AddressInput = {
  title: AddressTitle
  label: string
  full_address: string
  entrance: string
  floor: string
  apartment: string
  instructions: string
  latitude: number
  longitude: number
  gps_accuracy?: number | null
  is_default?: boolean
}

export type Address = AddressInput & { id: string; is_default: boolean }

export type PaymentMethod = 'CASH' | 'CLICK'
export type PaymentStatus = 'UNPAID' | 'PENDING' | 'PAID' | 'FAILED' | 'CANCELLED' | 'REFUND_PENDING' | 'REFUNDED'
export type OrderStatus =
  | 'PENDING_PAYMENT' | 'CONFIRMED' | 'PREPARING' | 'READY_FOR_DISPATCH' | 'ASSIGNED' | 'ACCEPTED'
  | 'PICKED_UP' | 'ON_THE_WAY' | 'DELIVERED' | 'CANCELLED' | 'FAILED_DELIVERY' | 'RETURNED'

export type OrderSummary = {
  id: string
  order_number: string
  status: OrderStatus
  payment_method: PaymentMethod
  payment_status: PaymentStatus
  total_amount: string
  item_count: number
  created_at: string
}

export type Order = OrderSummary & {
  subtotal: string
  discount: string
  delivery_fee: string
  delivery_address: Omit<Address, 'id' | 'is_default'>
  notes: string
  items: { id: string; product: string | null; product_name: string; volume_liters: string; quantity: number; total_price: string }[]
  history: { new_status: OrderStatus; created_at: string }[]
  courier: { id: string; full_name: string; phone?: string } | null
  cancel_reason: string
  rating: { stars: number; comment: string } | null
  payment: { collected_amount: string | null } | null
}

/** `balance` is negative when the customer owes money and positive when they paid in advance. */
export type Me = { id: string; full_name: string; balance: string }

export type CheckoutResult = Order & { click?: { payment_url: string } | { error: string } }

export type Tracking = {
  courier: { location?: { latitude: number; longitude: number } | null } | null
  destination: { latitude: number; longitude: number }
}

export type Config = {
  delivery_fee: string
  free_delivery_threshold: string
  min_order_amount: string
  payment_methods: PaymentMethod[]
  support_phone: string
  delivery_photo_required: boolean
  delivery_location_required: boolean
}
