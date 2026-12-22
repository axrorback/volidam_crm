import { useQuery } from '@tanstack/react-query'
import { AlertTriangle } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Card, ErrorBox, Input, PageHeader, Pagination, Select, StatusBadge, Table } from '../components/ui'
import { api } from '../lib/api'
import { formatDateTime, formatMoney, ORDER_STATUS_LABELS } from '../lib/format'
import type { OrderListItem, Paginated } from '../types'

export default function OrdersPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('search') ?? '')
  const filters = {
    page: Number(params.get('page') ?? 1),
    search: params.get('search') ?? undefined,
    status: params.get('status') ?? undefined,
    payment_method: params.get('payment_method') ?? undefined,
    is_flagged: params.get('is_flagged') ?? undefined,
    courier: params.get('courier') ?? undefined,
    customer: params.get('customer') ?? undefined,
    created_at__gte: params.get('from') ?? undefined,
    created_at__lte: params.get('to') ? `${params.get('to')}T23:59:59` : undefined,
  }
  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v)
    else next.delete(k)
    if (k !== 'page') next.delete('page')
    setParams(next)
  }
  const q = useQuery({ queryKey: ['orders', filters], queryFn: () => api.get<Paginated<OrderListItem>>('/admin/orders/', filters), refetchInterval: 20000 })

  return (
    <div>
      <PageHeader title="Buyurtmalar" />
      <Card>
        <div className="mb-3 flex flex-wrap gap-2">
          <form onSubmit={(e) => { e.preventDefault(); set('search', search) }} className="flex gap-2">
            <Input placeholder="Raqam, telefon yoki ism" value={search} onChange={(e) => setSearch(e.target.value)} className="w-64" />
          </form>
          <Select value={params.get('status') ?? ''} onChange={(e) => set('status', e.target.value)} className="w-48" aria-label="Holat">
            <option value="">Barcha holatlar</option>
            {Object.entries(ORDER_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Select value={params.get('payment_method') ?? ''} onChange={(e) => set('payment_method', e.target.value)} className="w-36" aria-label="To'lov usuli">
            <option value="">Barcha to'lovlar</option>
            <option value="CASH">Naqd</option>
            <option value="CLICK">Click</option>
          </Select>
          <Select value={params.get('is_flagged') ?? ''} onChange={(e) => set('is_flagged', e.target.value)} className="w-40" aria-label="Belgilangan">
            <option value="">Hammasi</option>
            <option value="true">Faqat belgilangan</option>
          </Select>
          <Input type="date" value={params.get('from') ?? ''} onChange={(e) => set('from', e.target.value)} className="w-36" aria-label="Dan" />
          <Input type="date" value={params.get('to') ?? ''} onChange={(e) => set('to', e.target.value)} className="w-36" aria-label="Gacha" />
        </div>
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          onRowClick={(r) => navigate(`/orders/${r.id}`)}
          columns={[
            { key: 'n', header: 'Raqam', render: (r) => <span className="flex items-center gap-1 font-medium">{r.is_flagged && <AlertTriangle className="h-4 w-4 text-red-500" />}{r.order_number}</span> },
            { key: 's', header: 'Holat', render: (r) => <StatusBadge status={r.status} /> },
            { key: 'c', header: 'Mijoz', render: (r) => <div>{r.customer_name}<div className="text-xs text-slate-500">{r.customer_phone}</div></div> },
            { key: 'k', header: 'Kuryer', render: (r) => r.courier_name ?? '—' },
            { key: 'p', header: "To'lov", render: (r) => <div>{r.payment_method === 'CASH' ? 'Naqd' : 'Click'} <StatusBadge status={r.payment_status} kind="payment" /></div> },
            { key: 'a', header: 'Summa', render: (r) => formatMoney(r.total_amount), className: 'text-right tabular-nums' },
            { key: 'd', header: 'Sana', render: (r) => formatDateTime(r.created_at) },
          ]}
        />
        {q.data && <Pagination page={filters.page} count={q.data.count} pageSize={q.data.page_size} onChange={(p) => set('page', String(p))} />}
      </Card>
    </div>
  )
}
