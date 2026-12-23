import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Balance, CourierNotes } from '../components/Balance'
import { ProofMap } from '../components/ProofMap'
import { ProofPhoto } from '../components/ProofPhoto'
import { ReviewButtons } from '../components/ReviewButtons'
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, StatusBadge, Table, Textarea } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { isAdmin, useAuth } from '../lib/auth'
import { formatDateTime, formatMoney, ORDER_STATUS_LABELS } from '../lib/format'
import type { Courier, OrderDetail, Paginated } from '../types'

export default function OrderDetailPage() {
  const { id } = useParams()
  const qc = useQueryClient()
  const admin = isAdmin(useAuth((s) => s.user))
  const q = useQuery({ queryKey: ['order', id], queryFn: () => api.get<OrderDetail>(`/admin/orders/${id}/`) })
  const [assignOpen, setAssignOpen] = useState(false)
  const [cancelOpen, setCancelOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const refresh = () => qc.invalidateQueries({ queryKey: ['order', id] })
  const action = useMutation({
    mutationFn: (a: string) => api.post(`/admin/orders/${id}/status/`, { action: a }),
    onSuccess: refresh,
    onError: (e) => setError(errorMessage(e)),
  })

  if (q.isLoading) return <Spinner />
  if (q.error || !q.data) return <ErrorBox error={q.error} />
  const o = q.data
  const canAssign = ['CONFIRMED', 'PREPARING', 'READY_FOR_DISPATCH', 'ASSIGNED', 'ACCEPTED'].includes(o.status)
  const canCancel = ['PENDING_PAYMENT', 'CONFIRMED', 'PREPARING', 'READY_FOR_DISPATCH', 'ASSIGNED', 'ACCEPTED'].includes(o.status)

  return (
    <div className="space-y-4">
      <PageHeader
        title={`Buyurtma ${o.order_number}`}
        actions={
          admin && (
            <>
              {o.status === 'CONFIRMED' && <Button variant="secondary" onClick={() => action.mutate('preparing')}>Tayyorlanmoqda</Button>}
              {['CONFIRMED', 'PREPARING'].includes(o.status) && <Button variant="secondary" onClick={() => action.mutate('ready')}>Jo'natishga tayyor</Button>}
              {o.status === 'FAILED_DELIVERY' && <Button variant="secondary" onClick={() => action.mutate('returned')}>Omborga qaytarildi</Button>}
              {canAssign && <Button onClick={() => setAssignOpen(true)}>{o.courier ? 'Qayta biriktirish' : 'Kuryer biriktirish'}</Button>}
              {canCancel && <Button variant="danger" onClick={() => setCancelOpen(true)}>Bekor qilish</Button>}
            </>
          )
        }
      />
      {error && <ErrorBox error={new Error(error)} />}
      {o.is_flagged && (
        <div className="flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          <AlertTriangle className="h-4 w-4" /> Bu buyurtma yetkazish joylashuvi bo'yicha belgilangan. Quyidagi isbotni tekshiring.
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Umumiy" className="xl:col-span-2">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-3">
            <Info label="Holat"><StatusBadge status={o.status} /></Info>
            <Info label="To'lov">{o.payment_method === 'CASH' ? 'Naqd' : 'Click'} <StatusBadge status={o.payment_status} kind="payment" /></Info>
            <Info label="Mijoz"><Link className="text-sky-700" to={`/customers/${o.customer}`}>{o.customer_name}</Link><div className="text-xs">{o.customer_phone}</div></Info>
            <Info label="Mijoz hisobi"><Balance value={o.customer_balance} /></Info>
            <Info label="Kuryer">{o.courier ? <Link className="text-sky-700" to={`/couriers/${o.courier}`}>{o.courier_name}</Link> : '—'}</Info>
            <Info label="Ombor">{o.warehouse_name ?? '—'}</Info>
            <Info label="Yaratilgan">{formatDateTime(o.created_at)}</Info>
            <Info label="Manzil">{o.delivery_address.full_address}{o.delivery_address.apartment && `, kv. ${o.delivery_address.apartment}`}</Info>
            <Info label="Kirish / qavat">{o.delivery_address.entrance || '—'} / {o.delivery_address.floor || '—'}</Info>
            <Info label="Tasdiqlashdagi masofa">{o.checkout_distance_m != null ? `${Math.round(o.checkout_distance_m)} m` : 'GPS berilmagan'}</Info>
            <Info label="Izoh">{o.notes || o.delivery_address.instructions || '—'}</Info>
            <Info label="Dispatch urinishlari">{o.dispatch_attempts}</Info>
            {o.cancel_reason && <Info label="Bekor sababi">{o.cancel_reason}</Info>}
            {o.failure_reason && <Info label="Yetkazilmaslik sababi">{o.failure_reason}</Info>}
          </dl>
          <div className="mt-4">
            <Table
              rows={o.items}
              rowKey={(i) => i.id}
              columns={[
                { key: 'p', header: 'Mahsulot', render: (i) => `${i.product_name} (${i.volume_liters} L)` },
                { key: 's', header: 'SKU', render: (i) => i.sku },
                { key: 'q', header: 'Soni', render: (i) => i.quantity, className: 'text-right' },
                { key: 'u', header: 'Narx', render: (i) => formatMoney(i.unit_price), className: 'text-right' },
                { key: 't', header: 'Jami', render: (i) => formatMoney(i.total_price), className: 'text-right' },
              ]}
            />
            <div className="mt-2 space-y-0.5 text-right text-sm">
              <div>Oraliq: {formatMoney(o.subtotal)}</div>
              <div>Chegirma: −{formatMoney(o.discount)}</div>
              <div>Yetkazish: {formatMoney(o.delivery_fee)}</div>
              <div className="text-base font-semibold">Jami: {formatMoney(o.total_amount)}</div>
              {o.payments.filter((p) => p.collected_amount !== null).map((p) => <div key={p.id}>Kuryer oldi: <b>{formatMoney(p.collected_amount)}</b></div>)}
            </div>
          </div>
        </Card>
        <Card title="Holatlar tarixi">
          <ol className="space-y-2 text-sm">
            {o.history.map((h, i) => (
              <li key={i} className="border-l-2 border-sky-200 pl-3">
                <div className="font-medium">{ORDER_STATUS_LABELS[h.new_status] ?? h.new_status}</div>
                <div className="text-xs text-slate-500">{formatDateTime(h.created_at)} · {h.actor_role}</div>
                {h.comment && <div className="text-xs text-slate-600">{h.comment}</div>}
              </li>
            ))}
          </ol>
        </Card>
      </div>

      {o.customer_notes.length > 0 && <Card title="Mijoz haqida oldingi kuryer izohlari"><CourierNotes notes={o.customer_notes} /></Card>}
      {o.delivery_proofs.map((p) => (
        <Card key={p.id} title={<span className="flex items-center gap-2">Yetkazish isboti {p.result !== 'NOT_CHECKED' && <><StatusBadge status={p.result} kind="raw" /> <StatusBadge status={p.review_status} kind="raw" /></>}</span>}>
          <div className="grid gap-4 lg:grid-cols-3">
            <ProofPhoto url={p.photo_url} />
            <ProofMap proof={p} />
            <dl className="space-y-1 text-sm">
              {p.distance_m != null && <Info label="Masofa">{Math.round(p.distance_m)} m{p.gps_accuracy != null && ` (GPS ±${Math.round(p.gps_accuracy)} m)`}</Info>}
              <Info label="Yakunlangan">{formatDateTime(p.captured_at)}</Info>
              <Info label="Serverga kelgan">{formatDateTime(p.server_received_at)}</Info>
              <Info label="Kuryer">{p.courier_name}</Info>
              {p.courier_note && <Info label="Kuryer izohi">{p.courier_note}</Info>}
              {p.review_status === 'PENDING' && admin && <ReviewButtons proofId={p.id} onDone={refresh} />}
            </dl>
          </div>
        </Card>
      ))}

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="To'lovlar">
          {o.payments.map((p) => (
            <div key={p.id} className="mb-3 text-sm">
              <div className="flex items-center gap-2">
                <b>{p.method}</b> <StatusBadge status={p.status} kind="payment" /> {formatMoney(p.amount)}
              </div>
              <div className="text-xs text-slate-500">{p.provider_order_id && `Click buyurtma ID: ${p.provider_order_id}`}</div>
              <ul className="mt-1 space-y-0.5 text-xs text-slate-600">
                {p.events?.map((e) => <li key={e.id}>{formatDateTime(e.created_at)} — {e.event} {e.new_status && `→ ${e.new_status}`}</li>)}
              </ul>
            </div>
          ))}
        </Card>
        <Card title="Kuryer takliflari">
          <Table
            rows={o.offers}
            rowKey={(r) => r.id}
            columns={[
              { key: 'c', header: 'Kuryer', render: (r) => r.courier_name },
              { key: 'k', header: 'Turi', render: (r) => (r.kind === 'ASSIGNMENT' ? 'Qo‘lda' : r.is_batch ? 'Guruh' : 'Avto') },
              { key: 's', header: 'Holat', render: (r) => <Badge>{r.status}</Badge> },
              { key: 'd', header: 'Masofa', render: (r) => (r.distance_m != null ? `${Math.round(r.distance_m)} m` : '—') },
              { key: 't', header: 'Vaqt', render: (r) => formatDateTime(r.created_at) },
            ]}
          />
        </Card>
      </div>
      <AssignModal open={assignOpen} orderId={o.id} onClose={() => setAssignOpen(false)} onDone={refresh} />
      <CancelModal open={cancelOpen} orderId={o.id} onClose={() => setCancelOpen(false)} onDone={refresh} />
    </div>
  )
}

function Info({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function AssignModal({ open, orderId, onClose, onDone }: { open: boolean; orderId: string; onClose: () => void; onDone: () => void }) {
  const [courierId, setCourierId] = useState('')
  const [comment, setComment] = useState('')
  const [error, setError] = useState<string | null>(null)
  const couriers = useQuery({ queryKey: ['couriers-online'], queryFn: () => api.get<Paginated<Courier>>('/admin/couriers/', { is_authorized: true, page_size: 100 }), enabled: open })
  const m = useMutation({
    mutationFn: () => api.post(`/admin/orders/${orderId}/assign/`, { courier_id: courierId, comment }),
    onSuccess: () => { onDone(); onClose() },
    onError: (e) => setError(errorMessage(e)),
  })
  return (
    <Modal open={open} title="Kuryer biriktirish" onClose={onClose}>
      <div className="space-y-3">
        <Field label="Kuryer">
          <Select value={courierId} onChange={(e) => setCourierId(e.target.value)}>
            <option value="">Tanlang…</option>
            {couriers.data?.results.map((c) => (
              <option key={c.id} value={c.id}>{c.full_name} — {c.is_online ? 'onlayn' : 'oflayn'}, faol: {c.active_orders ?? 0}</option>
            ))}
          </Select>
        </Field>
        <Field label="Izoh"><Input value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <Button onClick={() => m.mutate()} disabled={!courierId} loading={m.isPending}>Biriktirish</Button>
      </div>
    </Modal>
  )
}

function CancelModal({ open, orderId, onClose, onDone }: { open: boolean; orderId: string; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => api.post(`/admin/orders/${orderId}/cancel/`, { reason }),
    onSuccess: () => { onDone(); onClose() },
    onError: (e) => setError(errorMessage(e)),
  })
  return (
    <Modal open={open} title="Buyurtmani bekor qilish" onClose={onClose}>
      <div className="space-y-3">
        <p className="text-sm text-slate-600">Zaxira omborga qaytariladi. Click orqali to'langan bo'lsa, to'lov "Qaytarilmoqda" holatiga o'tadi: pulni Click kabinetida qaytarib, To'lovlar sahifasida belgilang.</p>
        <Field label="Sabab"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} /></Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <Button variant="danger" onClick={() => m.mutate()} loading={m.isPending} disabled={!reason.trim()}>Bekor qilish</Button>
      </div>
    </Modal>
  )
}
