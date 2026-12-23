import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from 'vitest'

import { setApp } from '../api/client'
import { CourierServer, FakeSocket, makeCourierOrder, makeOffer, openCourierApp } from './fake'
import { takenAt } from './photo'

// Leaflet needs real layout. The map itself is checked in a browser.
vi.mock('./StopsMap', () => ({ StopsMap: () => <div data-testid="map" /> }))

const user = userEvent.setup()
const button = (name: string | RegExp) => screen.findByRole('button', { name })
const emit = async (type: string, payload: unknown) => {
  await waitFor(() => expect(FakeSocket.last?.readyState).toBe(1))
  act(() => FakeSocket.last.emit(type, payload))
}

function withOrder(overrides = {}) {
  const server = new CourierServer()
  server.orders = [makeCourierOrder(overrides)]
  return server
}

beforeAll(() => setApp('courier'))
afterAll(() => setApp('customer'))
beforeEach(() => vi.useRealTimers())

describe('sign in', () => {
  test('uses the courier bot and keeps the token out of the socket address', async () => {
    const { server } = openCourierApp()
    expect(await screen.findByText('Jasur Karimov')).toBeVisible()
    expect(server.sent('POST /auth/telegram/')[0].body.app).toBe('courier')
    await waitFor(() => expect(FakeSocket.last).toBeDefined())
    expect(FakeSocket.last.url).toMatch(/\/ws\/courier\/$/)
    expect(FakeSocket.last.protocols).toEqual(['bearer.access'])
  })

  test('someone who is not a courier gets no access', async () => {
    const server = new CourierServer()
    server.failures.set('POST /auth/telegram/', { status: 403, code: 'COURIER_NOT_AUTHORIZED' })
    openCourierApp('/', server)
    expect(await screen.findByText("Ruxsat yo'q")).toBeVisible()
    expect(FakeSocket.all).toHaveLength(0)
  })
})

describe('shift', () => {
  test('starting work begins to report the position over the socket', async () => {
    const server = new CourierServer()
    server.online = false
    openCourierApp('/', server)
    await user.click(await button('Ishni boshlash'))
    expect(await screen.findByText('Ishdasiz')).toBeVisible()
    await waitFor(() => expect(FakeSocket.last.sent).toContainEqual({ type: 'location.update', latitude: 41.31, longitude: 69.28, accuracy: 8 }))
  })

  test('says so when the position is not available', async () => {
    openCourierApp('/', new CourierServer(), { gps: false })
    expect(await screen.findByText(/Joylashuvingiz ko'rinmayapti/)).toBeVisible()
    expect(await button('Qayta urinish')).toBeEnabled()
  })

  test('ending work with orders in hand asks first', async () => {
    const { server } = openCourierApp('/', withOrder())
    await user.click(await button('Tugatish'))
    expect(server.sent('POST /courier/offline/')).toHaveLength(0)
    await user.click(await button('Ha, tugatish'))
    expect(await button('Ishni boshlash')).toBeVisible()
  })
})

describe('offers', () => {
  test('a new offer appears at once and accepting it opens the order', async () => {
    const { server } = openCourierApp()
    await screen.findByText('Buyurtma kutilmoqda')
    await emit('offer.new', makeOffer())
    expect(await screen.findByRole('timer')).toHaveTextContent(/0:4\d/)
    await user.click(await button('Qabul qilish'))
    expect(await screen.findByRole('heading', { name: 'Yukni ombordan oling' })).toBeVisible()
    expect(server.sent('POST /courier/offers/f1/accept/')).toHaveLength(1)
  })

  test('accepting opens the order even if the socket removes the card first', async () => {
    const { server } = openCourierApp()
    await screen.findByText('Buyurtma kutilmoqda')
    await emit('offer.new', makeOffer())
    const answer = server.fetch
    vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
      if (url.includes('/accept/')) {
        act(() => FakeSocket.last.emit('offer.withdrawn', { offer_id: 'f1' }))
        await waitFor(() => expect(screen.queryByRole('timer')).toBeNull())
      }
      return answer(url, init)
    })
    await user.click(await button('Qabul qilish'))
    expect(await button('Yukni oldim')).toBeVisible()
  })

  test('an offer taken by someone else disappears', async () => {
    openCourierApp()
    await screen.findByText('Buyurtma kutilmoqda')
    await emit('offer.new', makeOffer())
    await screen.findByRole('timer')
    await emit('offer.withdrawn', { offer_id: 'f1' })
    await waitFor(() => expect(screen.queryByRole('timer')).toBeNull())
  })

  test('the countdown follows the server clock, not the phone', async () => {
    openCourierApp()
    await screen.findByText('Buyurtma kutilmoqda')
    await emit('pong', { ts: Date.now() / 1000 + 3600 }) // the phone is an hour behind
    await emit('offer.new', makeOffer({ expires_at: new Date(Date.now() + 3600_000 + 30_000).toISOString() }))
    expect(await screen.findByRole('timer')).toHaveTextContent(/0:(30|29)/)
  })

  test('on another page a link leads to the waiting offer', async () => {
    openCourierApp('/results')
    await screen.findByText('buyurtma yetkazildi')
    await emit('offer.new', makeOffer())
    await user.click(await screen.findByRole('link', { name: /Yangi buyurtma/ }))
    expect(await button('Qabul qilish')).toBeVisible()
  })
})

describe('delivery', () => {
  const photo = () => new File(['x'], 'p.jpg', { type: 'image/jpeg' })

  test('from pickup to delivered, without a photo or location', async () => {
    const { server } = openCourierApp('/orders/o1', withOrder(), { gps: false })
    await user.click(await button('Yukni oldim'))
    await user.click(await button("Yo'lga chiqdim"))
    await user.click(await screen.findByRole('link', { name: 'Yetkazishni yakunlash' }))
    expect(await screen.findByLabelText('Olingan summa')).toHaveValue('40\u00a0000') // the usual sum is ready
    expect(screen.getByText('Hisob teng')).toBeVisible()
    expect(screen.queryByText('Joylashuv')).toBeNull()
    await user.type(screen.getByLabelText('Izoh'), 'Domofon ishlamaydi')
    await user.click(await button('Yetkazdim'))
    expect(await screen.findByText(/Yetkazildi! Mijozga xabar berdik/)).toBeVisible()
    const { body } = server.sent('POST /courier/orders/o1/complete/')[0]
    expect(body).toMatchObject({ cash_amount: '40000', note: 'Domofon ishlamaydi' })
    expect(body).not.toHaveProperty('latitude')
    expect(body).not.toHaveProperty('photo')
  })

  test('taking less or more than needed shows the debt or the extra before sending', async () => {
    const settlement = { collected: null, balance: '-3000.00', due: '43000.00' }
    const { server } = openCourierApp('/orders/o1/deliver', withOrder({ status: 'ON_THE_WAY', settlement }))
    const input = await screen.findByLabelText('Olingan summa')
    expect(input).toHaveValue('43\u00a0000')
    await user.clear(input)
    expect(await button('Yetkazdim')).toBeDisabled()
    await user.type(input, '45000')
    expect(screen.getByText(/ortiqcha puli: 2.000/)).toBeVisible()
    await user.clear(input)
    await user.type(input, '24000')
    expect(screen.getByText(/Mijozning qarzi: 19.000/)).toBeVisible()
    await user.click(await button('Yetkazdim'))
    await waitFor(() => expect(server.sent('POST /courier/orders/o1/complete/')[0].body.cash_amount).toBe('24000'))
  })

  test('an old debt and earlier notes are on the order page', async () => {
    openCourierApp('/orders/o1', withOrder({
      settlement: { collected: null, balance: '-3000.00', due: '43000.00' },
      customer_notes: [{ id: 'n1', text: "It bor, qo'ng'iroq qiling", courier_name: 'Botir', created_at: '2026-12-20T09:05:00Z' }],
    }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/3 000 so'm qarzi bor.*43 000 so'm oling/)
    expect(screen.getByText('Mijozning oldingi qarzi')).toBeVisible()
    expect(screen.getByText(/It bor/)).toBeVisible()
  })

  test('a paid order asks for no cash', async () => {
    const settlement = { collected: null, balance: '0.00', due: '0.00' }
    const { server } = openCourierApp('/orders/o1/deliver', withOrder({ status: 'ON_THE_WAY', payment_method: 'CLICK', payment_status: 'PAID', settlement }))
    await user.click(await button('Yetkazdim'))
    await waitFor(() => expect(server.sent('POST /courier/orders/o1/complete/')).toHaveLength(1))
    expect(server.sent('POST /courier/orders/o1/complete/')[0].body).not.toHaveProperty('cash_amount')
  })

  test('with strict settings a photo and location are needed, and a far delivery waits for the administrator', async () => {
    const server = withOrder({ status: 'ON_THE_WAY' })
    server.review = server.strict = true
    openCourierApp('/orders/o1/deliver', server)
    expect(await screen.findByText(/Manzildan 0 m/)).toBeVisible()
    expect(await button('Yetkazdim')).toBeDisabled() // no photo yet
    await user.upload(screen.getByLabelText('Rasmga olish'), photo())
    await user.click(await button('Yetkazdim'))
    expect(await screen.findByRole('heading', { name: 'Administrator tekshiryapti' })).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Yetkazishni yakunlash' })).toBeNull()
    const { body } = server.sent('POST /courier/orders/o1/complete/')[0]
    expect(body).toMatchObject({ latitude: '41.31', longitude: '69.28', accuracy: '8', capture_source: 'camera' })
    expect(body.photo).toBeInstanceOf(File)
  })

  test('a photo keeps the time it was taken', () => {
    const old = new File(['x'], 'p.jpg', { lastModified: Date.now() - 86_400_000 })
    expect(Date.now() - new Date(takenAt(old)).getTime()).toBeGreaterThan(86_000_000)
    expect(Date.now() - new Date(takenAt(null)).getTime()).toBeLessThan(1_000)
  })

  test('a failed delivery needs a reason', async () => {
    const { server } = openCourierApp('/orders/o1', withOrder({ status: 'ON_THE_WAY' }))
    await user.click(await button("Yetkazib bo'lmadi"))
    expect(await button('Yuborish')).toBeDisabled()
    await user.click(screen.getByRole('radio', { name: 'Mijoz javob bermadi' }))
    await user.click(await button('Yuborish'))
    expect(await screen.findByRole('heading', { name: /Suvni omborga qaytaring/ })).toBeVisible()
    expect(server.sent('POST /courier/orders/o1/fail/')[0].body).toEqual({ reason: 'CUSTOMER_NO_ANSWER', note: '' })
  })

  test('an order can be given back before pickup', async () => {
    openCourierApp('/orders/o1', withOrder())
    await user.click(await button('Buyurtmani qaytarish'))
    await user.click(await button('Ha, qaytaraman'))
    expect(await screen.findByText('Buyurtma kutilmoqda')).toBeVisible()
  })
})

describe('messages and connection', () => {
  test('a message shows at once and counts as unread until opened', async () => {
    const { server } = openCourierApp()
    await screen.findByText('Jasur Karimov')
    server.unread = 1
    server.notifications = [{ id: 'n1', type: 'courier.order_cancelled', title: 'Buyurtma bekor qilindi', body: 'VLDM-26-001 endi yetkazilmaydi.', data: { order_id: 'o1' }, is_read: false, created_at: '2026-12-23T09:05:00Z' }]
    await emit('notification.new', server.notifications[0])
    expect(await screen.findByText(/VLDM-26-001 endi yetkazilmaydi/)).toBeVisible()
    await user.click(await screen.findByRole('link', { name: /1\s*Xabarlar/ }))
    expect(await screen.findByRole('heading', { name: 'Xabarlar' })).toBeVisible()
    await waitFor(() => expect(server.sent('POST /notifications/read-all/')).toHaveLength(1))
    expect(await screen.findByRole('link', { name: 'Xabarlar' })).toBeVisible()
  })

  test('a lost connection is shown, restored, and missed changes are loaded', async () => {
    const { server } = openCourierApp()
    await screen.findByText('Buyurtma kutilmoqda')
    await waitFor(() => expect(FakeSocket.last.readyState).toBe(1))
    act(() => FakeSocket.last.close())
    expect(await screen.findByText(/Aloqa uzildi/)).toBeVisible()
    server.orders = [makeCourierOrder()]
    expect(await screen.findByText('Yukni ombordan oling', {}, { timeout: 4_000 })).toBeVisible()
    expect(FakeSocket.all).toHaveLength(2)
    expect(screen.queryByText(/Aloqa uzildi/)).toBeNull()
  })
})
