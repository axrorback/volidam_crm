import { initData } from '../lib/telegram'

export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly details: unknown

  constructor(code: string, status: number, message = code, details: unknown = null) {
    super(message)
    this.code = code
    this.status = status
    this.details = details
  }
}

type Envelope<T> = { success: true; data: T } | { success: false; error: { code: string; message: string; details?: unknown } }
type Options = { method?: string; /** Sent as JSON, except FormData (files). */ body?: unknown; headers?: Record<string, string> }

const BASE = '/api/v1'
const TIMEOUT_MS = 20_000
const UPLOAD_TIMEOUT_MS = 60_000

export type AppKind = 'customer' | 'courier'
let app: AppKind = 'customer'

/** Which bot opened this page. Call before the first request. */
export function setApp(kind: AppKind) {
  app = kind
}

// Tokens stay in memory: reopening the Mini App signs in again with fresh Telegram data.
let access: string | null = null
let refresh: string | null = null
let pendingLogin: Promise<void> | null = null

async function send<T>(path: string, { method = 'GET', body, headers = {} }: Options = {}): Promise<T> {
  const form = body instanceof FormData
  let response: Response
  try {
    response = await fetch(BASE + path, {
      method,
      signal: AbortSignal.timeout(form ? UPLOAD_TIMEOUT_MS : TIMEOUT_MS),
      headers: {
        Accept: 'application/json',
        ...(body === undefined || form ? {} : { 'Content-Type': 'application/json' }),
        ...headers,
      },
      body: body === undefined || form ? (body as FormData | undefined) : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('NETWORK', 0)
  }
  if (response.status === 204) return undefined as T
  const payload = (await response.json().catch(() => null)) as Envelope<T> | null
  if (!payload) throw new ApiError('SERVER', response.status)
  if (!payload.success) throw new ApiError(payload.error.code, response.status, payload.error.message, payload.error.details)
  return payload.data
}

function deviceId(): string {
  try {
    const saved = localStorage.getItem('device_id')
    if (saved) return saved
    const created = crypto.randomUUID()
    localStorage.setItem('device_id', created)
    return created
  } catch {
    return crypto.randomUUID() // storage can be blocked in some webviews
  }
}

type Tokens = { access: string; refresh: string }

async function telegramLogin() {
  const tokens = await send<Tokens>('/auth/telegram/', {
    method: 'POST',
    body: { init_data: initData(), app, device_id: deviceId() },
  })
  ;({ access, refresh } = tokens)
}

async function renew() {
  if (refresh) {
    const token = refresh
    refresh = null // rotated: a refresh token works once
    try {
      const tokens = await send<Tokens>('/auth/refresh/', { method: 'POST', body: { refresh: token } })
      ;({ access, refresh } = tokens)
      return
    } catch (error) {
      if (error instanceof ApiError && error.code === 'NETWORK') {
        refresh = token
        throw error
      }
    }
  }
  await telegramLogin()
}

/** Sign in once, however many requests ask for it at the same moment. */
export function login(): Promise<void> {
  pendingLogin ??= renew().finally(() => {
    pendingLogin = null
  })
  return pendingLogin
}

export async function request<T>(path: string, options: Options = {}): Promise<T> {
  if (!access) await login()
  const used = access
  const withToken = () => send<T>(path, { ...options, headers: { ...options.headers, Authorization: `Bearer ${access}` } })
  try {
    return await withToken()
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
    if (access === used) await login()
    return withToken()
  }
}

/** For the WebSocket, which cannot send an Authorization header. */
export async function accessToken(renewed = false): Promise<string> {
  if (!access || renewed) await login()
  return access!
}

export function resetSession() {
  access = refresh = pendingLogin = null
}
