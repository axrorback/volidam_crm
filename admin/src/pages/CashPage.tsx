import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Balance } from '../components/Balance'
import { Card, ErrorBox, Input, PageHeader, Pagination, Select, StatCard, Table, Tabs } from '../components/ui'
import { api } from '../lib/api'
import { formatDateTime, formatMoney } from '../lib/format'
import type { BalanceSummary, CustomerRow, Paginated, Payment } from '../types'

type Side = 'debt' | 'credit'

/** Cash couriers really took, and the debts and overpayments it left. */
export default function CashPage() {
  const [tab, setTab] = useState<'balances' | 'cash'>('balances')
  const summary = useQuery({ queryKey: ['balance-summary'], queryFn: () => api.get<BalanceSummary>('/admin/customers/balance-summary/') })
  const s = summary.data
  return (
    <div>
      <PageHeader title="Naqd va qarzlar" />
      <ErrorBox error={summary.error} />
      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-2">
        <StatCard label="Mijozlarning qarzi" value={s ? formatMoney(s.debt) : '—'} hint={s && `${s.debtors} ta mijoz`} tone={s?.debtors ? 'red' : undefined} />
        <StatCard label="Mijozlarning ortiqcha puli" value={s ? formatMoney(s.credit) : '—'} hint={s && `${s.creditors} ta mijoz`} tone={s?.creditors ? 'green' : undefined} />
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'balances', label: 'Qarz va ortiqcha pullar' }, { value: 'cash', label: 'Kuryerlar olgan naqd' }]} />
      {tab === 'balances' ? <Balances /> : <CashTaken />}
    </div>
  )
}

function Balances() {
  const navigate = useNavigate()
  const [side, setSide] = useState<Side>('debt')
  const [page, setPage] = useState(1)
  const q = useQuery({
    queryKey: ['customers', 'balance', side, page],
    queryFn: () => api.get<Paginated<CustomerRow>>('/admin/customers/', { page, balance: side, ordering: side === 'debt' ? 'balance' : '-balance' }),
  })
  return (
    <Card>
      <Select value={side} onChange={(e) => { setSide(e.target.value as Side); setPage(1) }} className="mb-3 w-56" aria-label="Turi">
        <option value="debt">Qarzi borlar</option>
        <option value="credit">Ortiqcha to'laganlar</option>
      </Select>
      <ErrorBox error={q.error} />
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        onRowClick={(r) => navigate(`/customers/${r.id}`)}
        columns={[
          { key: 'n', header: 'Mijoz', render: (r) => <span className="font-medium">{r.full_name}</span> },
          { key: 'p', header: 'Telefon', render: (r) => <a className="text-sky-700" href={`tel:${r.phone}`} onClick={(e) => e.stopPropagation()}>{r.phone}</a> },
          { key: 'b', header: 'Hisob', render: (r) => <Balance value={r.balance} /> },
          { key: 'o', header: 'Buyurtmalar', render: (r) => r.order_count, className: 'text-right' },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
    </Card>
  )
}

function CashTaken() {
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const q = useQuery({
    queryKey: ['payments', 'cash', page, search],
    queryFn: () => api.get<Paginated<Payment>>('/admin/payments/', { page, method: 'CASH', status: 'PAID', ordering: '-paid_at', search: search || undefined }),
  })
  return (
    <Card>
      <Input placeholder="Buyurtma, mijoz ismi yoki telefoni" aria-label="Qidirish" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} className="mb-3 max-w-sm" />
      <ErrorBox error={q.error} />
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        columns={[
          { key: 'd', header: 'Vaqt', render: (r) => formatDateTime(r.paid_at) },
          { key: 'o', header: 'Buyurtma', render: (r) => <Link className="text-sky-700" to={`/orders/${r.order}`}>{r.order_number}</Link> },
          { key: 'm', header: 'Mijoz', render: (r) => <Link className="text-sky-700" to={`/customers/${r.customer}`}>{r.customer_name}</Link> },
          { key: 'c', header: 'Kuryer', render: (r) => r.collected_by_name ?? '—' },
          { key: 'a', header: 'Buyurtma summasi', render: (r) => formatMoney(r.amount), className: 'text-right tabular-nums' },
          { key: 't', header: 'Olingan', render: (r) => <b>{formatMoney(r.collected_amount)}</b>, className: 'text-right tabular-nums' },
          { key: 'f', header: 'Farq', render: (r) => <Difference payment={r} />, className: 'text-right tabular-nums' },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
    </Card>
  )
}

function Difference({ payment }: { payment: Payment }) {
  const value = payment.collected_amount === null ? 0 : Number(payment.collected_amount) - Number(payment.amount)
  if (!value) return <>—</>
  return <span className={value < 0 ? 'text-red-600' : 'text-emerald-600'}>{value < 0 ? '−' : '+'}{formatMoney(Math.abs(value))}</span>
}
