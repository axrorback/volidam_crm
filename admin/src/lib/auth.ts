import { create } from 'zustand'
import type { User } from '../types'

const REFRESH_KEY = 'volidam.admin.refresh'

interface AuthState {
  accessToken: string | null
  refreshToken: string | null
  user: User | null
  setSession: (access: string, refresh: string, user?: User | null) => void
  setUser: (user: User) => void
  clear: () => void
}

/**
 * Access token lives only in memory. The refresh token is kept in
 * sessionStorage (cleared when the browser closes) so a reload does not log
 * the operator out. Tokens are sent as Bearer headers, never cookies, so the
 * API is not exposed to CSRF.
 */
export const useAuth = create<AuthState>((set) => ({
  accessToken: null,
  refreshToken: sessionStorage.getItem(REFRESH_KEY),
  user: null,
  setSession: (access, refresh, user) => {
    sessionStorage.setItem(REFRESH_KEY, refresh)
    set((s) => ({ accessToken: access, refreshToken: refresh, user: user ?? s.user }))
  },
  setUser: (user) => set({ user }),
  clear: () => {
    sessionStorage.removeItem(REFRESH_KEY)
    set({ accessToken: null, refreshToken: null, user: null })
  },
}))

export const isAdmin = (u: User | null) => !!u && (u.role === 'ADMIN' || u.role === 'SUPERADMIN')
export const isStaff = (u: User | null) => !!u && (u.role === 'OPERATOR' || isAdmin(u))
