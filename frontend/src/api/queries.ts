import {
  keepPreviousData, QueryClient, useInfiniteQuery, useMutation, useQuery, useQueryClient,
} from '@tanstack/react-query'

import { ApiError, request } from './client'
import type {
  Address, AddressInput, Cart, CheckoutResult, Config, HomeFeed, Me, Order, OrderStatus, OrderSummary, Page,
  PaymentMethod, Product, Tracking,
} from './types'

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        // Only a lost connection or a server fault is worth another try.
        retry: (count, error) => count < 2 && error instanceof ApiError && (error.status === 0 || error.status >= 500),
      },
    },
  })
}

const MINUTE = 60_000

export const useMe = () => useQuery({ queryKey: ['me'], queryFn: () => request<Me>('/customers/me/') })

export const useConfig = () =>
  useQuery({ queryKey: ['config'], queryFn: () => request<Config>('/config/'), staleTime: 5 * MINUTE })

export const useHome = () =>
  useQuery({ queryKey: ['home'], queryFn: () => request<HomeFeed>('/catalog/home/'), staleTime: 5 * MINUTE })

export function useProducts(category: string, search: string) {
  return useInfiniteQuery({
    queryKey: ['products', category, search],
    queryFn: ({ pageParam }) => {
      const query = new URLSearchParams({ page: String(pageParam) })
      if (category) query.set('category', category)
      if (search) query.set('search', search)
      return request<Page<Product>>(`/catalog/products/?${query}`)
    },
    initialPageParam: 1,
    getNextPageParam: (last) => (last.next ? last.page + 1 : undefined),
    placeholderData: keepPreviousData,
  })
}

export const useProduct = (id: string) =>
  useQuery({ queryKey: ['product', id], queryFn: () => request<Product>(`/catalog/products/${id}/`) })

// Cart

const CART = ['cart']

export const useCart = () => useQuery({ queryKey: CART, queryFn: () => request<Cart>('/cart/') })

const setQuantity = (productId: string, quantity: number) =>
  request<Cart>(`/cart/products/${productId}/`, { method: 'PUT', body: { quantity } })

/** What the cart looks like while the server is still recalculating it. */
function withQuantity(cart: Cart | undefined, productId: string, quantity: number, product?: Product): Cart | undefined {
  if (!cart) return cart
  const known = cart.items.some((line) => line.product.id === productId)
  let items = cart.items
    .map((line) =>
      line.product.id === productId
        ? { ...line, quantity, line_total: String(Number(line.unit_price) * quantity) }
        : line,
    )
    .filter((line) => line.quantity > 0)
  if (!known && product && quantity > 0) {
    items = [...items, {
      id: product.id,
      product: { id: product.id, name: product.name, volume_liters: product.volume_liters, image: product.image },
      quantity,
      unit_price: product.effective_price,
      original_unit_price: product.price,
      line_total: String(Number(product.effective_price) * quantity),
      available_quantity: product.available_quantity,
      issues: [],
    }]
  }
  return { ...cart, items, item_count: items.reduce((sum, line) => sum + line.quantity, 0) }
}

type QuantityChange = { productId: string; quantity: number; product?: Product }

/** Changes show at once. They are sent one after another, and only the last answer is kept. */
export function useSetQuantity() {
  const client = useQueryClient()
  const last = () => client.isMutating({ mutationKey: CART }) === 1
  return useMutation({
    mutationKey: CART,
    scope: { id: 'cart' },
    mutationFn: ({ productId, quantity }: QuantityChange) => setQuantity(productId, quantity),
    onMutate: async ({ productId, quantity, product }) => {
      await client.cancelQueries({ queryKey: CART })
      client.setQueryData<Cart>(CART, (cart) => withQuantity(cart, productId, quantity, product))
    },
    onSuccess: (cart) => {
      if (last()) client.setQueryData(CART, cart)
    },
    onError: () => client.invalidateQueries({ queryKey: CART }),
  })
}

export function useRepeatOrder() {
  const client = useQueryClient()
  return useMutation({
    mutationKey: CART,
    scope: { id: 'cart' },
    /** Puts the order's products in the cart. Resolves to how many are no longer sold. */
    mutationFn: async (orderId: string) => {
      const order = await request<Order>(`/orders/${orderId}/`)
      let missing = 0
      for (const item of order.items) {
        if (!item.product) {
          missing += 1
          continue
        }
        try {
          await setQuantity(item.product, item.quantity)
        } catch (error) {
          if (!(error instanceof ApiError) || error.code !== 'PRODUCT_UNAVAILABLE') throw error
          missing += 1
        }
      }
      return missing
    },
    onSettled: () => client.invalidateQueries({ queryKey: CART }),
  })
}

// Addresses

const ADDRESSES = ['addresses']

export const useAddresses = () => useQuery({ queryKey: ADDRESSES, queryFn: () => request<Address[]>('/addresses/') })

export function useSaveAddress(id?: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: AddressInput) =>
      request<Address>(id ? `/addresses/${id}/` : '/addresses/', { method: id ? 'PATCH' : 'POST', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ADDRESSES }),
  })
}

export function useDeleteAddress() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => request<void>(`/addresses/${id}/`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ADDRESSES }),
  })
}

type Geocoded = { found: boolean; address: { display_name: string; road: string; house_number: string; neighbourhood: string; city: string } | null }

export const reverseGeocode = (latitude: number, longitude: number) =>
  request<Geocoded>(`/addresses/reverse-geocode/?latitude=${latitude}&longitude=${longitude}`)

// Orders

const ORDERS = ['orders']
const PAUSED: OrderStatus[] = ['DELIVERED', 'CANCELLED', 'RETURNED']
export const isFinal = (status: OrderStatus) => PAUSED.includes(status)

export const useOrders = () =>
  useInfiniteQuery({
    queryKey: ORDERS,
    queryFn: ({ pageParam }) => request<Page<OrderSummary>>(`/orders/?page=${pageParam}`),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.next ? last.page + 1 : undefined),
  })

export const useOrder = (id: string) =>
  useQuery({
    queryKey: ['order', id],
    queryFn: () => request<Order>(`/orders/${id}/`),
    refetchInterval: ({ state }) => {
      if (!state.data || isFinal(state.data.status)) return false
      return state.data.status === 'PENDING_PAYMENT' ? 4_000 : 15_000
    },
  })

export const useTracking = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: ['tracking', id],
    queryFn: () => request<Tracking>(`/orders/${id}/tracking/`),
    enabled,
    refetchInterval: 10_000,
  })

export type CheckoutInput = { address_id: string; payment_method: PaymentMethod; notes: string }

export function useCheckout() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ key, ...body }: CheckoutInput & { key: string }) =>
      request<CheckoutResult>('/orders/checkout/', {
        method: 'POST',
        headers: { 'Idempotency-Key': key },
        body: { ...body, address_confirmed: true },
      }),
    onSuccess: (order) => {
      client.setQueryData<Order>(['order', order.id], order)
    },
    // Also after an error: when the answer was lost, the order may exist all the same.
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ORDERS })
      void client.invalidateQueries({ queryKey: CART })
    },
  })
}

export const useStartPayment = () =>
  useMutation({
    mutationFn: (orderId: string) =>
      request<{ payment_url: string }>('/payments/click/initialize/', { method: 'POST', body: { order_id: orderId } }),
  })

function useOrderAction<T>(action: (id: string, value: T) => Promise<unknown>, id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (value: T) => action(id, value),
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['order', id] }),
        client.invalidateQueries({ queryKey: ORDERS }),
      ]),
  })
}

export const useCancelOrder = (id: string) =>
  useOrderAction((orderId, reason: string) => request(`/orders/${orderId}/cancel/`, { method: 'POST', body: { reason } }), id)

export const useRateOrder = (id: string) =>
  useOrderAction(
    (orderId, body: { stars: number; comment?: string }) => request(`/orders/${orderId}/rating/`, { method: 'POST', body }),
    id,
  )
