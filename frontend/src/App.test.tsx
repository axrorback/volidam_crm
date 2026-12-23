import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test } from 'vitest'

import { money as format } from './lib/format'
import { address, FakeServer, makeOrder, openApp } from './test/server'

const user = userEvent.setup()
/** Testing Library compares with ordinary spaces. */
const money = (value: string | number) => format(value).replaceAll('\u00a0', ' ')
const button = (name: string | RegExp) => screen.findByRole('button', { name })

function withCart(quantity = 2) {
  const server = new FakeServer()
  server.quantity = quantity
  return server
}

describe('sign in', () => {
  test('outside Telegram the app explains where to open it and calls nothing', () => {
    const { server } = openApp('/', { initData: '' })
    expect(screen.getByText("Volidam Telegram'da ishlaydi")).toBeVisible()
    expect(server.calls).toEqual([])
  })

  test('an unregistered user is sent back to the bot', async () => {
    const server = new FakeServer()
    server.failures.set('POST /auth/telegram/', { status: 403, code: 'TELEGRAM_NOT_LINKED' })
    openApp('/', { server })
    expect(await screen.findByText("Avval ro'yxatdan o'ting")).toBeVisible()
  })

  test('an expired session is renewed without the user noticing', async () => {
    const server = withCart()
    server.failures.set('GET /cart/', { status: 401, code: 'NOT_AUTHENTICATED' })
    openApp('/cart', { server })
    expect(await screen.findByRole('link', { name: 'Rasmiylashtirish' })).toBeVisible()
    expect(server.sent('POST /auth/telegram/')).toHaveLength(1)
    expect(server.sent('POST /auth/refresh/')).toHaveLength(1)
  })
})

describe('cart', () => {
  test('quick taps end with the last quantity', async () => {
    const { server } = openApp()
    await user.click(await button(/savatga qo'shish/))
    const plus = await button("Ko'paytirish")
    await user.click(plus)
    await user.click(plus)
    await waitFor(() => expect(server.quantity).toBe(3))
    expect(within(screen.getByRole('group', { name: /miqdori/ })).getByText('3')).toBeVisible()
  })

  test('a refused change goes back to the real quantity', async () => {
    const server = withCart(1)
    server.failures.set('PUT /cart/products/p1/', { status: 404, code: 'PRODUCT_UNAVAILABLE' })
    openApp('/cart', { server })
    await user.click(await button("Ko'paytirish"))
    expect(await screen.findByText('Bu mahsulot hozir sotuvda emas.')).toBeVisible()
    await waitFor(() => expect(within(screen.getByRole('group', { name: /miqdori/ })).getByText('1')).toBeVisible())
  })

  test('the last order goes back to the cart in one tap', async () => {
    const server = new FakeServer()
    server.orders = [makeOrder({ status: 'DELIVERED' })]
    openApp('/', { server })
    await user.click(await button("Oxirgi buyurtmani savatga qo'shish"))
    expect(await screen.findByRole('link', { name: 'Rasmiylashtirish' })).toBeVisible()
    expect(server.quantity).toBe(2)
  })
})

describe('checkout', () => {
  test('cash: from the cart to a confirmed order', async () => {
    const { server } = openApp('/cart', { server: withCart() })
    await user.click(await screen.findByRole('link', { name: 'Rasmiylashtirish' }))
    await user.type(await screen.findByLabelText('Buyurtmaga izoh'), 'Kechqurun')
    await user.click(await button(/Buyurtma berish/))
    expect(await screen.findByText('Buyurtmangiz qabul qilindi')).toBeVisible()
    expect(screen.getByText('VLDM-26-001')).toBeVisible()
    const [call] = server.sent('POST /orders/checkout/')
    expect(call.body).toEqual({ address_id: address.id, payment_method: 'CASH', notes: 'Kechqurun', address_confirmed: true })
    expect(call.headers['Idempotency-Key']).toBeTruthy()
  })

  test('an old debt is added to the cash, not to the order', async () => {
    const server = withCart()
    server.balance = '-3000.00'
    openApp('/checkout', { server })
    expect(await screen.findByText('Oldingi qarzingiz')).toBeVisible()
    const total = server.cart().total
    expect(await button(/Buyurtma berish/)).toHaveTextContent(money(total))
    expect(screen.getByText(money(Number(total) + 3000))).toBeVisible()
    await user.click(screen.getByRole('radio', { name: /Click/ }))
    expect(screen.queryByText('Oldingi qarzingiz')).toBeNull()
  })

  test('the order shows what the courier really took', async () => {
    const server = new FakeServer()
    server.orders = [makeOrder({ status: 'DELIVERED', payment_status: 'PAID', payment: { collected_amount: '37000.00' } })]
    openApp('/orders/o1', { server })
    expect(await screen.findByText("Kam to'landi")).toBeVisible()
    expect(screen.getByText(money(3000))).toBeVisible()
  })

  test('Click: opens the payment page but never calls the order paid by itself', async () => {
    const { server, openLink } = openApp('/checkout', { server: withCart() })
    await user.click(await screen.findByRole('radio', { name: /Click/ }))
    await user.click(await button(/Click bilan to'lash/))
    expect(await screen.findByRole('heading', { name: "To'lov kutilmoqda" })).toBeVisible()
    expect(openLink).toHaveBeenCalledWith('https://pay.example/1')
    expect(screen.queryByText(/To'langan$/)).toBeNull()

    server.orders = [makeOrder({ payment_method: 'CLICK', payment_status: 'PAID' })] // the payment.click event arrived
    expect(await screen.findByText("Click. To'langan", {}, { timeout: 6_000 })).toBeVisible()
  }, 10_000)

  test('Click failing after the order was made still leads to the order', async () => {
    const server = withCart()
    server.click = { error: 'CLICK_UNAVAILABLE' }
    const { openLink } = openApp('/checkout', { server })
    await user.click(await screen.findByRole('radio', { name: /Click/ }))
    await user.click(await button(/Click bilan to'lash/))
    expect(await screen.findByText(/Click javob bermadi/)).toBeVisible()
    expect(await screen.findByRole('heading', { name: "To'lov kutilmoqda" })).toBeVisible() // the toast comes a moment earlier
    expect(await button(/Click bilan to'lash/)).toBeEnabled()
    expect(openLink).not.toHaveBeenCalled()
  })

  test('Click is not offered when the server does not support it', async () => {
    const server = withCart()
    server.config.payment_methods = ['CASH']
    openApp('/checkout', { server })
    expect(await screen.findByRole('radio', { name: /Naqd/ })).toBeVisible()
    expect(screen.queryByRole('radio', { name: /Click/ })).toBeNull()
  })

  test('a retry after a lost connection reuses the idempotency key', async () => {
    const server = withCart()
    server.failures.set('POST /orders/checkout/', { status: 0, code: '' })
    openApp('/checkout', { server })
    await user.click(await button(/Buyurtma berish/))
    expect(await screen.findByText(/Internet aloqasi yo'q/)).toBeVisible()
    await user.click(await button(/Buyurtma berish/))
    expect(await screen.findByText('Buyurtmangiz qabul qilindi')).toBeVisible()
    const keys = server.sent('POST /orders/checkout/').map((call) => call.headers['Idempotency-Key'])
    expect(keys).toHaveLength(2)
    expect(keys[0]).toBe(keys[1])
  })

  test('without an address the order cannot be sent', async () => {
    const server = withCart()
    server.addresses = []
    openApp('/checkout', { server })
    expect(await button(/Buyurtma berish/)).toBeDisabled()
    expect(screen.getByRole('link', { name: "Manzil qo'shish" })).toBeVisible()
  })
})

describe('order', () => {
  test('cancelling asks first', async () => {
    const server = new FakeServer()
    server.orders = [makeOrder()]
    openApp('/orders/o1', { server })
    await user.click(await button('Buyurtmani bekor qilish'))
    expect(server.sent('POST /orders/o1/cancel/')).toHaveLength(0)
    await user.click(await button('Ha, bekor qilish'))
    expect(await screen.findByRole('heading', { name: 'Bekor qilindi' })).toBeVisible()
  })

  test('a delivered order can be rated', async () => {
    const server = new FakeServer()
    server.orders = [makeOrder({ status: 'DELIVERED' })]
    openApp('/orders/o1', { server })
    await user.click(await button('4 yulduz'))
    await user.type(await screen.findByLabelText('Sharh'), 'Tez keldi')
    await user.click(await button('Sharhni yuborish'))
    await waitFor(() => expect(server.orders[0].rating).toEqual({ stars: 4, comment: 'Tez keldi' }))
  })

  test('the courier phone is shown only when the server sends it', async () => {
    const server = new FakeServer()
    server.orders = [makeOrder({ status: 'ACCEPTED', courier: { id: 'k', full_name: 'Jasur', phone: '+998901112233' } })]
    openApp('/orders/o1', { server })
    expect(await screen.findByRole('link', { name: "Qo'ng'iroq" })).toHaveAttribute('href', 'tel:+998901112233')
  })
})
