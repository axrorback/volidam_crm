import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Layout } from '../components/Layout'
import { useAuth } from '../lib/auth'
import type { User } from '../types'

vi.mock('../lib/ws', () => ({ useSocket: () => ({ connected: false, send: () => false }) }))
vi.mock('../lib/api', async (orig) => {
  const mod = await orig<typeof import('../lib/api')>()
  return { ...mod, api: { ...mod.api, get: vi.fn().mockResolvedValue({ unread: 0, results: [] }) } }
})

const renderAs = (role: User['role']) => {
  useAuth.setState({ user: { id: 'u', phone: '+998900000000', full_name: 'Test', role, is_active: true, date_joined: '', last_login: null } })
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter><Layout /></MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Layout navigation', () => {
  beforeEach(() => useAuth.setState({ user: null }))

  it('shows operators only support, orders and customers', () => {
    renderAs('OPERATOR')
    expect(screen.getByText("Qo'llab-quvvatlash")).toBeInTheDocument()
    expect(screen.getByText('Buyurtmalar')).toBeInTheDocument()
    expect(screen.getByText('Mijozlar')).toBeInTheDocument()
    expect(screen.queryByText('Sozlamalar')).not.toBeInTheDocument()
    expect(screen.queryByText("To'lovlar")).not.toBeInTheDocument()
  })

  it('shows admins the full menu including support', () => {
    renderAs('ADMIN')
    expect(screen.getByText('Sozlamalar')).toBeInTheDocument()
    expect(screen.getByText("Qo'llab-quvvatlash")).toBeInTheDocument()
    expect(screen.getByText('Analitika')).toBeInTheDocument()
  })
})
