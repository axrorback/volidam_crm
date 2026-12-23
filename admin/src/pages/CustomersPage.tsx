import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Balance } from '../components/Balance'
import { Badge, Card, ErrorBox, Input, PageHeader, Pagination, Select, Table } from '../components/ui'
import { api } from '../lib/api'
import { formatDateTime, formatMoney } from '../lib/format'
import type { CustomerRow, Paginated } from '../types'

export default function CustomersPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('search') ?? '')
  const filters = {
    page: Number(params.get('page') ?? 1),
    search: params.get('search') ?? undefined,
    is_active: params.get('is_active') ?? undefined,
    ordering: params.get('ordering') ?? undefined,
  }
  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v)
    else next.delete(k)
    if (k !== 'page') next.delete('page')
    setParams(next)
  }
  const q = useQuery({ queryKey: ['customers', filters], queryFn: () => api.get<Paginated<CustomerRow>>('/admin/customers/', filters) })
  return (
    <div>
      <PageHeader title="Mijozlar" />
      <Card>
        <div className="mb-3 flex flex-wrap gap-2">
          <form onSubmit={(e) => { e.preventDefault(); set('search', search) }}>
            <Input placeholder="Telefon yoki ism" value={search} onChange={(e) => setSearch(e.target.value)} className="w-64" />
          </form>
          <Select value={params.get('is_active') ?? ''} onChange={(e) => set('is_active', e.target.value)} className="w-40" aria-label="Holat">
            <option value="">Hammasi</option>
            <option value="true">Faol</option>
            <option value="false">Bloklangan</option>
          </Select>
          <Select value={params.get('ordering') ?? ''} onChange={(e) => set('ordering', e.target.value)} className="w-52" aria-label="Saralash">
            <option value="">Yangi ro'yxatdan o'tganlar</option>
            <option value="-order_count">Ko'p buyurtma</option>
            <option value="-total_spent">Ko'p xarid</option>
          </Select>
        </div>
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          onRowClick={(r) => navigate(`/customers/${r.id}`)}
          columns={[
            { key: 'n', header: 'Ism', render: (r) => <span className="font-medium">{r.full_name}</span> },
            { key: 'p', header: 'Telefon', render: (r) => r.phone },
            { key: 'o', header: 'Buyurtmalar', render: (r) => r.order_count, className: 'text-right' },
            { key: 't', header: 'Jami xarid', render: (r) => formatMoney(r.total_spent), className: 'text-right tabular-nums' },
            { key: 'b', header: 'Hisob', render: (r) => (Number(r.balance) ? <Balance value={r.balance} /> : '—') },
            { key: 's', header: 'Holat', render: (r) => (r.is_active ? <Badge tone="green">Faol</Badge> : <Badge tone="red">Bloklangan</Badge>) },
            { key: 'd', header: "Ro'yxatdan o'tgan", render: (r) => formatDateTime(r.date_joined) },
          ]}
        />
        {q.data && <Pagination page={filters.page} count={q.data.count} pageSize={q.data.page_size} onChange={(p) => set('page', String(p))} />}
      </Card>
    </div>
  )
}
