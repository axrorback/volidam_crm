import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { request } from '../api/client'
import type { Page } from '../api/types'
import { useLive } from './live'
import type { CourierOrder, DeliveryResult, Notification, Offer, Profile, Statistics } from './types'

const ROOT = 'courier'
const PROFILE = [ROOT, 'profile']
const OFFERS = [ROOT, 'offers']
const ORDERS = [ROOT, 'orders']
const NOTIFICATIONS = [ROOT, 'notifications']
const UNREAD = [ROOT, 'unread']
const orderKey = (id: string) => [...ORDERS, 'one', id]

const post = <T>(path: string, body: unknown = {}) => request<T>(`/courier${path}`, { method: 'POST', body })

/** The socket brings changes. Polling takes over only while it is down. */
const usePolling = (ms: number) => (useLive((s) => s.offline) ? ms : false)

// Cache updates from the socket

export const refreshAll = (client: QueryClient) => client.invalidateQueries({ queryKey: [ROOT] })

export const refreshWork = (client: QueryClient) =>
  Promise.all([PROFILE, ORDERS].map((queryKey) => client.invalidateQueries({ queryKey })))

export const refreshNotifications = (client: QueryClient) =>
  Promise.all([NOTIFICATIONS, UNREAD].map((queryKey) => client.invalidateQueries({ queryKey })))

export const setOffers = (client: QueryClient, offers: Offer[]) => client.setQueryData(OFFERS, offers)

export const addOffer = (client: QueryClient, offer: Offer) =>
  client.setQueryData<Offer[]>(OFFERS, (old = []) => [offer, ...old.filter((o) => o.offer_id !== offer.offer_id)])

export const removeOffer = (client: QueryClient, id: string) =>
  client.setQueryData<Offer[]>(OFFERS, (old = []) => old.filter((o) => o.offer_id !== id))

// Shift

export const useProfile = () => useQuery({ queryKey: PROFILE, queryFn: () => request<Profile>('/courier/profile/') })

export function useShift() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (online: boolean) => post<Profile>(online ? '/online/' : '/offline/'),
    onSuccess: (profile) => {
      client.setQueryData(PROFILE, profile)
      void client.invalidateQueries({ queryKey: ORDERS })
      void client.invalidateQueries({ queryKey: OFFERS })
    },
  })
}

// Offers

export const useOffers = () =>
  useQuery({ queryKey: OFFERS, queryFn: () => request<Offer[]>('/courier/offers/'), refetchInterval: usePolling(5_000) })

export function useAnswerOffer(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (accept: boolean) => post<{ orders?: CourierOrder[] }>(`/offers/${id}/${accept ? 'accept' : 'reject'}/`),
    onSuccess: () => {
      removeOffer(client, id)
      return refreshWork(client)
    },
    onError: () => client.invalidateQueries({ queryKey: OFFERS }),
  })
}

// Orders

export const useActiveOrders = () =>
  useQuery({
    queryKey: [...ORDERS, 'active'],
    queryFn: async () => (await request<Page<CourierOrder>>('/courier/orders/?group=active')).results,
    refetchInterval: usePolling(15_000),
  })

export const useHistory = (group: 'completed' | 'failed') =>
  useInfiniteQuery({
    queryKey: [...ORDERS, group],
    queryFn: ({ pageParam }) => request<Page<CourierOrder>>(`/courier/orders/?group=${group}&page=${pageParam}`),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.next ? last.page + 1 : undefined),
  })

export const useCourierOrder = (id: string) =>
  useQuery({ queryKey: orderKey(id), queryFn: () => request<CourierOrder>(`/courier/orders/${id}/`), refetchInterval: usePolling(15_000) })

export type OrderAction =
  | { action: 'accept' | 'pickup' | 'start' | 'reject' }
  | { action: 'cash-collected'; body: { amount: string } }
  | { action: 'fail'; body: { reason: string; note: string } }
  | { action: 'release'; body: { reason: string } }

export function useOrderAction(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (input: OrderAction) => post<unknown>(`/orders/${id}/${input.action}/`, 'body' in input ? input.body : {}),
    onSuccess: async (result, { action }) => {
      if (action === 'release' || action === 'reject') {
        // The order is no longer this courier's, so it must not be asked for again.
        client.removeQueries({ queryKey: orderKey(id) })
        await Promise.all([PROFILE, OFFERS, [...ORDERS, 'active']].map((queryKey) => client.invalidateQueries({ queryKey })))
        return
      }
      client.setQueryData(orderKey(id), result)
      if (action === 'accept') await client.invalidateQueries({ queryKey: OFFERS })
      await refreshWork(client)
    },
    onError: () => refreshWork(client),
  })
}

export function useCompleteDelivery(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (form: FormData) => post<DeliveryResult>(`/orders/${id}/complete/`, form),
    onSuccess: ({ order }) => {
      client.setQueryData(orderKey(id), order)
      void client.invalidateQueries({ queryKey: [ROOT, 'statistics'] })
      return refreshWork(client)
    },
  })
}

// Results and messages

export const useStatistics = (dateFrom: string) =>
  useQuery({
    queryKey: [ROOT, 'statistics', dateFrom],
    queryFn: () => request<Statistics>(`/courier/statistics/${dateFrom && `?date_from=${dateFrom}`}`),
  })

export const useUnread = () =>
  useQuery({
    queryKey: UNREAD,
    queryFn: async () => (await request<{ unread: number }>('/notifications/unread-count/')).unread,
    refetchInterval: usePolling(30_000),
  })

export const useNotifications = () =>
  useInfiniteQuery({
    queryKey: NOTIFICATIONS,
    queryFn: ({ pageParam }) => request<Page<Notification>>(`/notifications/?page=${pageParam}`),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.next ? last.page + 1 : undefined),
  })

export function useReadAll() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => request('/notifications/read-all/', { method: 'POST', body: {} }),
    onSuccess: () => client.setQueryData(UNREAD, 0),
  })
}
