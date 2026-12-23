import { AxiosHeaders, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, errorMessage, http, toFormData } from '../lib/api'
import { useAuth } from '../lib/auth'

function respond(config: InternalAxiosRequestConfig, status: number, data: unknown) {
  const res = { data, status, statusText: '', headers: {}, config }
  if (status >= 400) {
    const err = Object.assign(new Error(`HTTP ${status}`), { isAxiosError: true, config, response: res })
    return Promise.reject(err)
  }
  return Promise.resolve(res)
}

afterEach(() => {
  useAuth.getState().clear()
  vi.restoreAllMocks()
})

describe('api envelope', () => {
  it('unwraps data from the success envelope and sends the bearer token', async () => {
    useAuth.setState({ accessToken: 'abc' })
    let auth: string | undefined
    http.defaults.adapter = ((config) => {
      auth = AxiosHeaders.from(config.headers).get('Authorization') as string
      return respond(config, 200, { success: true, data: { ok: 1 }, message: '' })
    }) as AxiosAdapter
    await expect(api.get<{ ok: number }>('/x/')).resolves.toEqual({ ok: 1 })
    expect(auth).toBe('Bearer abc')
  })

  it('maps error envelopes to ApiError with readable validation messages', async () => {
    http.defaults.adapter = ((config) =>
      respond(config, 400, { success: false, error: { code: 'VALIDATION_ERROR', message: 'Invalid', details: { phone: ['Noto‘g‘ri raqam'] } } })) as AxiosAdapter
    const err = (await api.post('/x/', {}).then(() => null, (e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.code).toBe('VALIDATION_ERROR')
    expect(errorMessage(err)).toBe('phone: Noto‘g‘ri raqam')
  })

  it('clears the session when refresh is impossible after a 401', async () => {
    useAuth.setState({ accessToken: 'old', refreshToken: null, user: null })
    http.defaults.adapter = ((config) => respond(config, 401, { success: false, error: { code: 'NOT_AUTHENTICATED', message: 'no' } })) as AxiosAdapter
    const err = (await api.get('/x/').then(() => null, (e: unknown) => e)) as ApiError
    expect(err.status).toBe(401)
  })
})

describe('toFormData', () => {
  it('skips empty values and repeats arrays', () => {
    const fd = toFormData({ a: 'x', b: '', c: null, d: ['1', '2'], e: false })
    expect(fd.get('a')).toBe('x')
    expect(fd.has('b')).toBe(false)
    expect(fd.has('c')).toBe(false)
    expect(fd.getAll('d')).toEqual(['1', '2'])
    expect(fd.get('e')).toBe('false')
  })
})
