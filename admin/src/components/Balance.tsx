import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../lib/api'
import { formatDateTime, formatMoney } from '../lib/format'
import type { BalanceEntry, CustomerNote, Paginated } from '../types'
import { Badge, Button, Card, Field, Input, Modal, Pagination, Select, Table } from './ui'

/** Below zero the customer owes money, above zero they have paid in advance. */
export function Balance({ value }: { value: string | number }) {
  const amount = Number(value)
  if (!amount) return <Badge>Hisob teng</Badge>
  return amount < 0 ? <Badge tone="red">Qarz: {formatMoney(-amount)}</Badge> : <Badge tone="green">Ortiqcha: {formatMoney(amount)}</Badge>
}

export function CourierNotes({ notes }: { notes: CustomerNote[] }) {
  return (
    <ul className="space-y-2 text-sm">
      {notes.map((n) => (
        <li key={n.id} className="border-l-2 border-amber-200 pl-3">
          <div>{n.text}</div>
          <div className="text-xs text-slate-500">
            {n.courier_name} · {formatDateTime(n.created_at)} · <Link className="text-sky-700" to={`/orders/${n.order_id}`}>{n.order_number}</Link>
          </div>
        </li>
      ))}
      {!notes.length && <li className="text-slate-400">Izohlar yo'q</li>}
    </ul>
  )
}

const KIND_LABELS: Record<BalanceEntry['kind'], string> = { ORDER: 'Buyurtmada farq', REFUND: "Buyurtma puli qaytarilgan", MANUAL: 'Admin kiritgan' }

export function BalanceHistory({ customerId, canEdit }: { customerId: string; canEdit: boolean }) {
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState(false)
  const url = `/admin/customers/${customerId}/balance-entries/`
  const q = useQuery({ queryKey: ['balance-entries', customerId, page], queryFn: () => api.get<Paginated<BalanceEntry>>(url, { page }) })
  return (
    <Card title="Qarz va ortiqcha to'lovlar" actions={canEdit && <Button variant="secondary" onClick={() => setOpen(true)}>Pul yozish</Button>}>
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        columns={[
          { key: 'd', header: 'Vaqt', render: (r) => formatDateTime(r.created_at) },
          { key: 'k', header: 'Sabab', render: (r) => (r.order ? <>{KIND_LABELS[r.kind]}: <Link className="text-sky-700" to={`/orders/${r.order}`}>{r.order_number}</Link></> : KIND_LABELS[r.kind]) },
          { key: 'a', header: 'Summa', render: (r) => <span className={Number(r.amount) < 0 ? 'text-red-600' : 'text-emerald-600'}>{Number(r.amount) > 0 ? '+' : '−'}{formatMoney(Math.abs(Number(r.amount)))}</span>, className: 'text-right tabular-nums' },
          { key: 'w', header: 'Kim', render: (r) => r.actor_name ?? '—' },
          { key: 'c', header: 'Izoh', render: (r) => r.comment || '—' },
        ]}
      />
      {q.data && q.data.count > q.data.page_size && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      {open && <AdjustModal url={url} onClose={() => setOpen(false)} />}
    </Card>
  )
}

function AdjustModal({ url, onClose }: { url: string; onClose: () => void }) {
  const qc = useQueryClient()
  const [direction, setDirection] = useState<'in' | 'out'>('in')
  const [amount, setAmount] = useState('')
  const [comment, setComment] = useState('')
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => api.post(url, { amount: direction === 'in' ? amount : `-${amount}`, comment }),
    onSuccess: () => {
      for (const key of ['balance-entries', 'customer', 'customers', 'balance-summary']) void qc.invalidateQueries({ queryKey: [key] })
      onClose()
    },
    onError: (e) => setError(errorMessage(e)),
  })
  return (
    <Modal open title="Pul yozish" onClose={onClose}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <p className="text-sm text-slate-600">Buyurtmadan tashqari olingan yoki berilgan pul uchun. Mijozga xabar boradi.</p>
        <Field label="Nima bo'ldi?">
          <Select value={direction} onChange={(e) => setDirection(e.target.value as 'in' | 'out')}>
            <option value="in">Mijoz pul berdi (qarzi kamayadi)</option>
            <option value="out">Mijozga pul qaytardik (ortiqchasi kamayadi)</option>
          </Select>
        </Field>
        <Field label="Summa (so'm)"><Input type="number" min={1} step={1} required value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
        <Field label="Izoh"><Input maxLength={255} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Masalan: kartaga o'tkazdi" /></Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <Button type="submit" loading={save.isPending} disabled={!(Number(amount) > 0)}>Saqlash</Button>
      </form>
    </Modal>
  )
}
