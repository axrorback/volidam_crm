import { useMutation, useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Pagination, Select, Table } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { formatDateTime, formatDuration } from '../lib/format'
import type { Courier, Paginated } from '../types'

export default function CouriersPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('search') ?? '')
  const [creating, setCreating] = useState(false)
  const filters = {
    page: Number(params.get('page') ?? 1),
    search: params.get('search') ?? undefined,
    is_online: params.get('is_online') ?? undefined,
    is_authorized: params.get('is_authorized') ?? undefined,
  }
  const set = (k: string, v: string) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v)
    else next.delete(k)
    if (k !== 'page') next.delete('page')
    setParams(next)
  }
  const q = useQuery({ queryKey: ['couriers', filters], queryFn: () => api.get<Paginated<Courier>>('/admin/couriers/', filters), refetchInterval: 30000 })
  return (
    <div>
      <PageHeader title="Kuryerlar" actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Kuryer qo'shish</Button>} />
      <Card>
        <div className="mb-3 flex flex-wrap gap-2">
          <form onSubmit={(e) => { e.preventDefault(); set('search', search) }}>
            <Input placeholder="Telefon yoki ism" value={search} onChange={(e) => setSearch(e.target.value)} className="w-64" />
          </form>
          <Select value={params.get('is_online') ?? ''} onChange={(e) => set('is_online', e.target.value)} className="w-40" aria-label="Onlayn">
            <option value="">Hammasi</option>
            <option value="true">Onlayn</option>
            <option value="false">Oflayn</option>
          </Select>
          <Select value={params.get('is_authorized') ?? ''} onChange={(e) => set('is_authorized', e.target.value)} className="w-44" aria-label="Ruxsat">
            <option value="">Ruxsat: hammasi</option>
            <option value="true">Ruxsat berilgan</option>
            <option value="false">Ruxsatsiz</option>
          </Select>
        </div>
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          onRowClick={(r) => navigate(`/couriers/${r.id}`)}
          columns={[
            { key: 'n', header: 'Ism', render: (r) => <div className="font-medium">{r.full_name}<div className="text-xs text-slate-500">{r.phone}</div></div> },
            { key: 'o', header: 'Holat', render: (r) => <CourierBadges c={r} /> },
            { key: 'a', header: 'Faol buyurtma', render: (r) => r.active_orders ?? 0, className: 'text-right' },
            { key: 'd', header: 'Yetkazgan', render: (r) => r.total_delivered, className: 'text-right' },
            { key: 'f', header: 'Muvaffaqiyatsiz', render: (r) => r.total_failed, className: 'text-right' },
            { key: 't', header: "O'rtacha vaqt", render: (r) => formatDuration(r.average_delivery_seconds) },
            { key: 'l', header: 'Oxirgi joylashuv', render: (r) => formatDateTime(r.last_location_at) },
          ]}
        />
        {q.data && <Pagination page={filters.page} count={q.data.count} pageSize={q.data.page_size} onChange={(p) => set('page', String(p))} />}
      </Card>
      <CreateCourierModal open={creating} onClose={() => setCreating(false)} onCreated={(c) => navigate(`/couriers/${c.id}`)} />
    </div>
  )
}

export function CourierBadges({ c }: { c: Courier }) {
  return (
    <div className="flex flex-wrap gap-1">
      {c.is_online ? <Badge tone="green">Onlayn</Badge> : <Badge>Oflayn</Badge>}
      {!c.is_authorized && <Badge tone="amber">Ruxsatsiz</Badge>}
      {!c.is_active && <Badge tone="red">O'chirilgan</Badge>}
    </div>
  )
}

function CreateCourierModal({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (c: Courier) => void }) {
  const [form, setForm] = useState({ full_name: '', phone: '+998', vehicle_type: '', vehicle_capacity_liters: '', max_active_orders: '' })
  const [error, setError] = useState<string | null>(null)
  const create = useMutation({
    mutationFn: () =>
      api.post<Courier>('/admin/couriers/', {
        full_name: form.full_name,
        phone: form.phone,
        vehicle_type: form.vehicle_type,
        vehicle_capacity_liters: form.vehicle_capacity_liters ? Number(form.vehicle_capacity_liters) : null,
        max_active_orders: form.max_active_orders ? Number(form.max_active_orders) : null,
      }),
    onSuccess: onCreated,
    onError: (e) => setError(errorMessage(e)),
  })
  const submit = (e: FormEvent) => { e.preventDefault(); setError(null); create.mutate() }
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal open={open} title="Yangi kuryer" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm text-slate-500">Kuryer mobil ilovaga shu telefon raqami va SMS kod orqali kiradi. Ruxsat berilgandan keyingina buyurtma oladi.</p>
        <Field label="To'liq ism"><Input required value={form.full_name} onChange={upd('full_name')} /></Field>
        <Field label="Telefon"><Input required value={form.phone} onChange={upd('phone')} placeholder="+998901234567" /></Field>
        <Field label="Transport turi"><Input value={form.vehicle_type} onChange={upd('vehicle_type')} placeholder="Damas, Labo…" /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Sig'im (litr)" hint="Bo'sh qolsa — tizim sozlamasi"><Input type="number" min={1} value={form.vehicle_capacity_liters} onChange={upd('vehicle_capacity_liters')} /></Field>
          <Field label="Maks. faol buyurtma"><Input type="number" min={1} max={50} value={form.max_active_orders} onChange={upd('max_active_orders')} /></Field>
        </div>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" loading={create.isPending}>Yaratish</Button>
        </div>
      </form>
    </Modal>
  )
}
