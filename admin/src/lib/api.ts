import axios, { AxiosError, type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'
import { useAuth } from './auth'

export const API_URL = import.meta.env.VITE_API_URL ?? '/api/v1'

export class ApiError extends Error {
  code: string
  status: number
  details?: unknown
  constructor(code: string, message: string, status: number, details?: unknown) {
    super(message)
    this.code = code
    this.status = status
    this.details = details
  }
}

export const http = axios.create({ baseURL: API_URL, timeout: 20000 })

http.interceptors.request.use((config) => {
  const token = useAuth.getState().accessToken
  if (token) config.headers.set('Authorization', `Bearer ${token}`)
  return config
})

let refreshing: Promise<string> | null = null

/** Run a single shared refresh request; concurrent 401s wait for it. */
export function refreshAccessToken(): Promise<string> {
  if (!refreshing) {
    const refresh = useAuth.getState().refreshToken
    refreshing = (async () => {
      if (!refresh) throw new ApiError('NO_REFRESH', 'Session expired', 401)
      const res = await axios.post(`${API_URL}/auth/refresh/`, { refresh })
      const data = res.data.data as { access: string; refresh: string }
      useAuth.getState().setSession(data.access, data.refresh)
      return data.access
    })().finally(() => {
      refreshing = null
    })
  }
  return refreshing
}

type RetryConfig = InternalAxiosRequestConfig & { _retried?: boolean }

http.interceptors.response.use(
  (res) => res,
  async (error: AxiosError<{ error?: { code: string; message: string; details?: unknown } }>) => {
    const config = error.config as RetryConfig | undefined
    const status = error.response?.status ?? 0
    const isRefreshCall = config?.url?.includes('/auth/refresh/')
    if (status === 401 && config && !config._retried && !isRefreshCall && useAuth.getState().refreshToken) {
      config._retried = true
      try {
        const token = await refreshAccessToken()
        config.headers.set('Authorization', `Bearer ${token}`)
        return http(config)
      } catch {
        useAuth.getState().clear()
      }
    }
    const body = error.response?.data?.error
    throw new ApiError(body?.code ?? (status ? 'HTTP_ERROR' : 'NETWORK_ERROR'), body?.message ?? error.message, status, body?.details)
  },
)

async function unwrap<T>(p: Promise<{ data: { data: T } }>): Promise<T> {
  const res = await p
  return res.data.data
}

export const api = {
  get: <T>(url: string, params?: Record<string, unknown>) => unwrap<T>(http.get(url, { params })),
  post: <T>(url: string, body?: unknown, config?: AxiosRequestConfig) => unwrap<T>(http.post(url, body, config)),
  patch: <T>(url: string, body?: unknown) => unwrap<T>(http.patch(url, body)),
  put: <T>(url: string, body?: unknown) => unwrap<T>(http.put(url, body)),
  delete: (url: string) => http.delete(url).then(() => undefined),
  blob: (url: string, params?: Record<string, unknown>) => http.get(url, { params, responseType: 'blob' }).then((r) => r.data as Blob),
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === 'VALIDATION_ERROR' && err.details && typeof err.details === 'object') {
      return Object.entries(err.details as Record<string, unknown>)
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : String(v)}`)
        .join('; ')
    }
    return err.message
  }
  return err instanceof Error ? err.message : 'Xatolik yuz berdi'
}

export function toFormData(values: Record<string, unknown>): FormData {
  const fd = new FormData()
  Object.entries(values).forEach(([k, v]) => {
    if (v === undefined || v === null || v === '') return
    if (v instanceof Blob) fd.append(k, v)
    else if (Array.isArray(v)) v.forEach((item) => fd.append(k, String(item)))
    else fd.append(k, String(v))
  })
  return fd
}

export async function downloadFile(url: string, params: Record<string, unknown>, filename: string) {
  const blob = await api.blob(url, params)
  const href = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = href
  a.download = filename
  a.click()
  URL.revokeObjectURL(href)
}
