import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Pagination, Select, StatusBadge, Table } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { formatDateTime, formatMoney, PAYMENT_STATUS_LABELS } from '../lib/format'
import type { Paginated, Payment } from '../types'

export default function PaymentsPage() {
  const [page, setPage] = useState(1)
  const [method, setMethod] = useState('')
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<Payment | null>(null)
  const q = useQuery({
    queryKey: ['payments', page, method, status, search],
    queryFn: () => api.get<Paginated<Payment>>('/admin/payments/', { page, method: method || undefined, status: status || undefined, search: search || undefined }),
  })
  return (
    <div>
      <PageHeader title="To'lovlar" />
      <Card>
        <div className="mb-3 flex flex-wrap gap-2">
          <Input placeholder="Buyurtma raqami yoki tranzaksiya ID" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} className="w-72" />
          <Select value={method} onChange={(e) => { setMethod(e.target.value); setPage(1) }} className="w-36" aria-label="Usul">
            <option value="">Barcha usullar</option>
            <option value="CASH">Naqd</option>
            <option value="CLICK">Click</option>
          </Select>
          <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }} className="w-48" aria-label="Holat">
            <option value="">Barcha holatlar</option>
            {Object.entries(PAYMENT_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </div>
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          onRowClick={setSelected}
          columns={[
            { key: 'o', header: 'Buyurtma', render: (r) => <Link className="text-sky-700" to={`/orders/${r.order}`} onClick={(e) => e.stopPropagation()}>{r.order_number}</Link> },
            { key: 'm', header: 'Usul', render: (r) => (r.method === 'CASH' ? 'Naqd' : 'Click') },
            { key: 's', header: 'Holat', render: (r) => <StatusBadge status={r.status} kind="payment" /> },
            { key: 'a', header: 'Summa', render: (r) => formatMoney(r.amount), className: 'text-right' },
            { key: 't', header: 'Click ID', render: (r) => r.provider_trans_id ?? '—' },
            { key: 'p', header: "To'langan", render: (r) => formatDateTime(r.paid_at) },
            { key: 'c', header: 'Yaratilgan', render: (r) => formatDateTime(r.created_at) },
          ]}
        />
        {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      </Card>
      {selected && <PaymentModal payment={selected} onClose={() => setSelected(null)} onChanged={() => { setSelected(null); q.refetch() }} />}
    </div>
  )
}

function PaymentModal({ payment, onClose, onChanged }: { payment: Payment; onClose: () => void; onChanged: () => void }) {
  const [reason, setReason] = useState('')
  const [manual, setManual] = useState(payment.method === 'CASH')
  const [error, setError] = useState<string | null>(null)
  const refund = useMutation({
    mutationFn: () => api.post(`/payments/${payment.id}/refund/`, { reason, manual }),
    onSuccess: onChanged,
    onError: (e) => setError(errorMessage(e)),
  })
  const refundable = ['PAID', 'REFUND_PENDING'].includes(payment.status)
  return (
    <Modal open title={`To'lov — ${payment.order_number}`} onClose={onClose} wide>
      <dl className="grid grid-cols-2 gap-2 text-sm md:grid-cols-3">
        <div><dt className="text-xs text-slate-500">Holat</dt><dd><StatusBadge status={payment.status} kind="payment" /></dd></div>
        <div><dt className="text-xs text-slate-500">Summa</dt><dd>{formatMoney(payment.amount)}</dd></div>
        <div><dt className="text-xs text-slate-500">Merchant trans ID</dt><dd className="break-all">{payment.merchant_trans_id}</dd></div>
        <div><dt className="text-xs text-slate-500">Click trans ID</dt><dd>{payment.provider_trans_id ?? '—'}</dd></div>
        <div><dt className="text-xs text-slate-500">Naqd yig'gan</dt><dd>{payment.collected_by_name ?? '—'}</dd></div>
        <div><dt className="text-xs text-slate-500">Qaytarilgan</dt><dd>{formatDateTime(payment.refunded_at)}</dd></div>
        {payment.failure_reason && <div className="col-span-full text-red-600">{payment.failure_reason}</div>}
      </dl>
      <h3 className="mb-1 mt-4 text-sm font-semibold">Hodisalar</h3>
      <ul className="max-h-64 space-y-1 overflow-y-auto text-xs">
        {payment.events?.map((ev) => (
          <li key={ev.id} className="rounded bg-slate-50 p-2">
            <span className="font-medium">{ev.event}</span> {ev.previous_status} → {ev.new_status} · {formatDateTime(ev.created_at)}
            {Object.keys(ev.data ?? {}).length > 0 && <pre className="mt-1 whitespace-pre-wrap text-[11px] text-slate-500">{JSON.stringify(ev.data, null, 1)}</pre>}
          </li>
        ))}
      </ul>
      {refundable && (
        <div className="mt-4 space-y-2 rounded border border-amber-200 bg-amber-50 p-3">
          <div className="text-sm font-semibold">Pulni qaytarish</div>
          <Field label="Sabab"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={manual} onChange={(e) => setManual(e.target.checked)} />
            Qo'lda qaytarildi (Click API chaqirilmaydi — pul boshqa yo'l bilan qaytarilgan)
          </label>
          {payment.method === 'CLICK' && !manual && <p className="text-xs text-slate-600">Click Merchant API orqali qaytarish so'raladi. Natija Click javobiga qarab belgilanadi.</p>}
          {error && <div className="text-sm text-red-600">{error}</div>}
          <Button variant="danger" loading={refund.isPending} onClick={() => confirm("Pulni qaytarishni tasdiqlaysizmi?") && refund.mutate()}>Qaytarish</Button>
        </div>
      )}
    </Modal>
  )
}
