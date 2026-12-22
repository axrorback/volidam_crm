import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { useAuth } from '../lib/auth'
import SupportPage from '../pages/SupportPage'

const sent: unknown[] = []
vi.mock('../lib/ws', () => ({
  useSocket: () => ({ connected: true, send: (d: unknown) => { sent.push(d); return true } }),
}))

const conv = {
  id: 'c1', subject: 'Suv kelmadi', topic: 'ORDER', status: 'OPEN',
  requester: { id: 'u1', full_name: 'Ali Valiyev', phone: '+998901112233', role: 'CUSTOMER' },
  assigned_operator: null, order_id: 'o1', order_number: 'VLDM-26-001', last_message_at: null,
  last_message_preview: 'Salom, buyurtma qayerda?', operator_unread: 2, requester_unread: 0, created_at: '2026-12-20T10:00:00Z',
}
const post = vi.fn().mockResolvedValue({})
vi.mock('../lib/api', async (orig) => {
  const mod = await orig<typeof import('../lib/api')>()
  return {
    ...mod,
    api: {
      ...mod.api,
      post: (...args: unknown[]) => post(...args),
      get: vi.fn(async (url: string) => {
        if (url.endsWith('/stats/')) return { open: 1, assigned: 0, mine: 0, resolved: 3, operators: [{ id: 'op2', full_name: 'Operator 2', role: 'OPERATOR' }] }
        if (url.endsWith('/conversations/')) return [conv]
        return {
          conversation: conv,
          has_more: false,
          messages: [{ id: 1, conversation_id: 'c1', sender_id: 'u1', sender_role: 'CUSTOMER', sender_name: 'Ali Valiyev', kind: 'TEXT', body: 'Salom, buyurtma qayerda?', has_attachment: false, client_id: '', created_at: '2026-12-20T10:00:00Z' }],
          context: { user: { id: 'u1', full_name: 'Ali Valiyev', phone: '+998901112233', role: 'CUSTOMER', date_joined: '2026-01-01T00:00:00Z', is_active: true }, recent_orders: [] },
        }
      }),
    },
  }
})

describe('Operator support dashboard', () => {
  it('lists the queue, opens a chat and replies over the socket', async () => {
    useAuth.setState({ user: { id: 'op1', phone: '+998900000001', full_name: 'Operator 1', role: 'OPERATOR', is_active: true, date_joined: '', last_login: null } })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/support/c1']}>
          <Routes><Route path="/support/:id" element={<SupportPage />} /></Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
    expect(await screen.findByText('Suv kelmadi', { selector: 'div.font-semibold' })).toBeInTheDocument()
    expect(screen.getAllByText('Salom, buyurtma qayerda?').length).toBeGreaterThan(0)
    expect(screen.getByText('Jonli')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Xabar'), 'Kuryer yo‘lda')
    await userEvent.click(screen.getByLabelText('Yuborish'))
    await waitFor(() => expect(sent).toContainEqual(expect.objectContaining({ type: 'message.send', body: 'Kuryer yo‘lda' })))

    await userEvent.click(screen.getByText("O'zimga olish"))
    await waitFor(() => expect(post).toHaveBeenCalledWith('/support/operator/conversations/c1/assign/', {}))
  })
})
