import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { BalanceHistory } from '../components/Balance'
import CashPage from '../pages/CashPage'

const page = (results: unknown[]) => ({ count: results.length, page: 1, page_size: 20, results })
const get = vi.fn(async (url: string, _params?: object) => {
  if (url.endsWith('/balance-summary/')) return { debt: '3000.00', credit: '0.00', debtors: 1, creditors: 0 }
  if (url.endsWith('/balance-entries/')) return page([{ id: 'b1', kind: 'ORDER', amount: '-3000.00', order: 'o1', order_number: 'VLDM-26-001', actor_name: 'Jasur', comment: '', created_at: '2026-12-23T10:00:00Z' }])
  if (url === '/admin/customers/') return page([{ id: 'u1', full_name: 'Ali Valiyev', phone: '+998901112233', balance: '-3000.00', order_count: 2 }])
  return page([{ id: 'p1', order: 'o1', order_number: 'VLDM-26-001', customer: 'u1', customer_name: 'Ali Valiyev', collected_by_name: 'Jasur', amount: '27000.00', collected_amount: '24000.00', paid_at: '2026-12-23T10:00:00Z' }])
})
const post = vi.fn().mockResolvedValue({})
vi.mock('../lib/api', async (orig) => {
  const mod = await orig<typeof import('../lib/api')>()
  return { ...mod, api: { ...mod.api, get: (url: string, params?: object) => get(url, params), post: (...args: unknown[]) => post(...args) } }
})

const show = (node: ReactNode) =>
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter>{node}</MemoryRouter></QueryClientProvider>)
const digits = (el: HTMLElement) => el.textContent!.replace(/\D/g, '')

describe('cash and debts', () => {
  beforeEach(() => post.mockClear())

  it('lists debtors, and separately the cash couriers took', async () => {
    show(<CashPage />)
    const debtor = (await screen.findByText('Ali Valiyev')).closest('tr')!
    expect(digits(within(debtor).getByText(/^Qarz/))).toBe('3000')
    expect(get).toHaveBeenCalledWith('/admin/customers/', { page: 1, balance: 'debt', ordering: 'balance' })

    await userEvent.click(screen.getByText('Kuryerlar olgan naqd'))
    const row = (await screen.findByText('VLDM-26-001')).closest('tr')!
    expect(within(row).getAllByRole('cell').slice(4).map(digits)).toEqual(['27000', '24000', '3000'])
    expect(within(row).getByText(/^−/)).toHaveClass('text-red-600')
  })

  it('records money given back as a negative amount', async () => {
    show(<BalanceHistory customerId="u1" canEdit />)
    await userEvent.click(await screen.findByText('Pul yozish'))
    await userEvent.selectOptions(screen.getByLabelText("Nima bo'ldi?"), 'out')
    await userEvent.type(screen.getByLabelText("Summa (so'm)"), '2000')
    await userEvent.click(screen.getByText('Saqlash'))
    await waitFor(() => expect(post).toHaveBeenCalledWith('/admin/customers/u1/balance-entries/', { amount: '-2000', comment: '' }))
  })

  it('operators cannot record money', async () => {
    show(<BalanceHistory customerId="u1" canEdit={false} />)
    expect(await screen.findByText('VLDM-26-001')).toBeInTheDocument()
    expect(screen.queryByText('Pul yozish')).toBeNull()
  })
})
