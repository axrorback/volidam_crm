import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Balance, BalanceHistory, CourierNotes } from '../components/Balance'
import { Badge, Button, Card, ErrorBox, PageHeader, Pagination, Spinner, StatCard, StatusBadge, Table } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { isAdmin, useAuth } from '../lib/auth'
import { formatDateTime, formatMoney } from '../lib/format'
import type { CustomerDetail, OrderListItem, Paginated } from '../types'

export default function CustomerDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const admin = isAdmin(useAuth((s) => s.user))
  const [page, setPage] = useState(1)
  const [error, setError] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['customer', id], queryFn: () => api.get<CustomerDetail>(`/admin/customers/${id}/`) })
  const orders = useQuery({ queryKey: ['customer-orders', id, page], queryFn: () => api.get<Paginated<OrderListItem>>(`/admin/customers/${id}/orders/`, { page }) })
  const toggle = useMutation({
    mutationFn: (suspend: boolean) => api.post(`/admin/customers/${id}/${suspend ? 'suspend' : 'reactivate'}/`),
    onSuccess: () => q.refetch(),
    onError: (e) => setError(errorMessage(e)),
  })
  if (q.isLoading) return <Spinner />
  if (!q.data) return <ErrorBox error={q.error} />
  const c = q.data
  return (
    <div className="space-y-4">
      <PageHeader
        title={c.full_name}
        actions={admin && (c.is_active
          ? <Button variant="danger" onClick={() => confirm('Mijozni bloklaysizmi? Barcha sessiyalari yopiladi.') && toggle.mutate(true)}>Bloklash</Button>
          : <Button onClick={() => toggle.mutate(false)}>Faollashtirish</Button>)}
      />
      {error && <div className="text-sm text-red-600">{error}</div>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 2xl:grid-cols-5">
        <StatCard label="Telefon" value={<a className="text-sky-700" href={`tel:${c.phone}`}>{c.phone}</a>} />
        <StatCard label="Buyurtmalar" value={c.order_count} />
        <StatCard label="Jami xarid" value={formatMoney(c.total_spent)} />
        <StatCard label="Hisob" value={<Balance value={c.balance} />} />
        <StatCard label="Holat" value={c.is_active ? <Badge tone="green">Faol</Badge> : <Badge tone="red">Bloklangan</Badge>} hint={`Ro'yxatdan: ${formatDateTime(c.date_joined)}`} />
      </div>
      <BalanceHistory customerId={c.id} canEdit={admin} />
      <Card title="Kuryer izohlari"><CourierNotes notes={c.courier_notes} /></Card>
      <Card title="Manzillar">
        <ul className="divide-y text-sm">
          {c.addresses.map((a) => (
            <li key={a.id} className="py-2">
              <span className="font-medium">{a.title || a.label || 'Manzil'}</span> {a.is_default && <Badge tone="blue">Asosiy</Badge>}
              <div className="text-slate-600">{a.full_address}</div>
              <div className="text-xs text-slate-400">{a.latitude.toFixed(6)}, {a.longitude.toFixed(6)}</div>
            </li>
          ))}
          {!c.addresses.length && <li className="py-2 text-slate-400">Manzillar yo'q</li>}
        </ul>
      </Card>
      <Card title="Buyurtmalar tarixi">
        <Table
          loading={orders.isLoading}
          rows={orders.data?.results}
          rowKey={(r) => r.id}
          onRowClick={(r) => navigate(`/orders/${r.id}`)}
          columns={[
            { key: 'n', header: 'Raqam', render: (r) => r.order_number },
            { key: 's', header: 'Holat', render: (r) => <StatusBadge status={r.status} /> },
            { key: 'p', header: "To'lov", render: (r) => <StatusBadge status={r.payment_status} kind="payment" /> },
            { key: 'a', header: 'Summa', render: (r) => formatMoney(r.total_amount), className: 'text-right' },
            { key: 'd', header: 'Sana', render: (r) => formatDateTime(r.created_at) },
          ]}
        />
        {orders.data && <Pagination page={page} count={orders.data.count} pageSize={orders.data.page_size} onChange={setPage} />}
      </Card>
    </div>
  )
}
