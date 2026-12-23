import { useMutation, useQuery } from '@tanstack/react-query'
import 'leaflet/dist/leaflet.css'
import { useState } from 'react'
import { CircleMarker, MapContainer, Polyline, TileLayer } from 'react-leaflet'
import { useNavigate, useParams } from 'react-router-dom'
import { DateRangeFilter, type RangeValue } from '../components/DateRange'
import { Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Pagination, Spinner, StatCard, StatusBadge, Table, Tabs } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { formatDateTime, formatDuration, formatMoney } from '../lib/format'
import type { Courier, CourierStats, OrderListItem, Paginated, Shift } from '../types'
import { CourierBadges } from './CouriersPage'

type Tab = 'deliveries' | 'shifts' | 'track'

export default function CourierDetailPage() {
  const { id } = useParams()
  const [range, setRange] = useState<RangeValue>({ preset: '30d' })
  const [tab, setTab] = useState<Tab>('deliveries')
  const [editing, setEditing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['courier', id], queryFn: () => api.get<Courier>(`/admin/couriers/${id}/`) })
  const stats = useQuery({ queryKey: ['courier-stats', id, range], queryFn: () => api.get<CourierStats>(`/admin/couriers/${id}/statistics/`, { ...range }) })
  const act = useMutation({
    mutationFn: (action: string) => api.post<Courier>(`/admin/couriers/${id}/${action}/`),
    onSuccess: () => q.refetch(),
    onError: (e) => setError(errorMessage(e)),
  })
  if (q.isLoading) return <Spinner />
  if (!q.data) return <ErrorBox error={q.error} />
  const c = q.data
  const s = stats.data
  return (
    <div className="space-y-4">
      <PageHeader
        title={c.full_name}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => setEditing(true)}>Tahrirlash</Button>
            {c.is_authorized
              ? <Button variant="secondary" onClick={() => act.mutate('revoke')}>Ruxsatni olish</Button>
              : <Button onClick={() => act.mutate('authorize')}>Ruxsat berish</Button>}
            {c.is_active
              ? <Button variant="danger" onClick={() => confirm("Kuryerni o'chirasizmi? U oflayn qilinadi va sessiyalari yopiladi.") && act.mutate('deactivate')}>O'chirish</Button>
              : <Button onClick={() => act.mutate('activate')}>Faollashtirish</Button>}
          </div>
        }
      />
      {error && <div className="text-sm text-red-600">{error}</div>}
      <Card>
        <div className="flex flex-wrap items-center gap-6 text-sm">
          <CourierBadges c={c} />
          <span><a className="text-sky-700" href={`tel:${c.phone}`}>{c.phone}</a></span>
          <span>Transport: {c.vehicle_type || '—'} · {c.vehicle_capacity_liters ?? 'standart'} L · maks. {c.max_active_orders ?? 'standart'} buyurtma</span>
          <span>Ishlay boshlagan: {formatDateTime(c.working_since)}</span>
          <span>Oxirgi onlayn: {formatDateTime(c.last_online_at)}</span>
        </div>
      </Card>
      <div className="flex justify-end"><DateRangeFilter value={range} onChange={setRange} /></div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <StatCard label="Yetkazilgan" value={s?.delivered ?? '—'} hint={`Jami: ${c.total_delivered}`} />
        <StatCard label="Muvaffaqiyatsiz" value={s?.failed ?? '—'} tone={s?.failed ? 'red' : undefined} />
        <StatCard label="Yig'ilgan naqd" value={s ? formatMoney(s.cash_collected) : '—'} />
        <StatCard label="Takliflar (qabul/rad/o'tgan)" value={s ? `${s.offers_accepted}/${s.offers_rejected}/${s.offers_expired}` : '—'} />
        <StatCard label="O'rtacha yetkazish" value={formatDuration(c.average_delivery_seconds)} />
      </div>
      <Card>
        <Tabs<Tab> value={tab} onChange={setTab} tabs={[{ value: 'deliveries', label: 'Yetkazishlar' }, { value: 'shifts', label: 'Smenalar' }, { value: 'track', label: 'Harakat izi' }]} />
        <div className="pt-3">
          {tab === 'deliveries' && <Deliveries id={id!} />}
          {tab === 'shifts' && <Shifts id={id!} />}
          {tab === 'track' && <Track id={id!} />}
        </div>
      </Card>
      <EditModal open={editing} courier={c} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); q.refetch() }} />
    </div>
  )
}

function Deliveries({ id }: { id: string }) {
  const navigate = useNavigate()
  const [group, setGroup] = useState('')
  const [page, setPage] = useState(1)
  const q = useQuery({ queryKey: ['courier-deliveries', id, group, page], queryFn: () => api.get<Paginated<OrderListItem>>(`/admin/couriers/${id}/deliveries/`, { group: group || undefined, page }) })
  return (
    <div>
      <div className="mb-2 flex gap-2">
        {[['', 'Hammasi'], ['delivered', 'Yetkazilgan'], ['failed', 'Muvaffaqiyatsiz']].map(([v, l]) => (
          <Button key={v} variant={group === v ? 'primary' : 'secondary'} onClick={() => { setGroup(v); setPage(1) }}>{l}</Button>
        ))}
      </div>
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        onRowClick={(r) => navigate(`/orders/${r.id}`)}
        columns={[
          { key: 'n', header: 'Raqam', render: (r) => r.order_number },
          { key: 's', header: 'Holat', render: (r) => <StatusBadge status={r.status} /> },
          { key: 'c', header: 'Mijoz', render: (r) => r.customer_name },
          { key: 'a', header: 'Summa', render: (r) => formatMoney(r.total_amount), className: 'text-right' },
          { key: 'd', header: 'Yetkazildi', render: (r) => formatDateTime(r.delivered_at) },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
    </div>
  )
}

function Shifts({ id }: { id: string }) {
  const [page, setPage] = useState(1)
  const q = useQuery({ queryKey: ['courier-shifts', id, page], queryFn: () => api.get<Paginated<Shift>>(`/admin/couriers/${id}/shifts/`, { page }) })
  return (
    <div>
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        columns={[
          { key: 's', header: 'Boshlandi', render: (r) => formatDateTime(r.started_at) },
          { key: 'e', header: 'Tugadi', render: (r) => (r.ended_at ? formatDateTime(r.ended_at) : 'Davom etmoqda') },
          { key: 'd', header: 'Davomiylik', render: (r) => formatDuration(r.duration_seconds) },
          { key: 'r', header: 'Sabab', render: (r) => r.end_reason || '—' },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
    </div>
  )
}

interface TrackPoint { latitude: number; longitude: number; accuracy: number | null; recorded_at: string }

function Track({ id }: { id: string }) {
  const q = useQuery({ queryKey: ['courier-track', id], queryFn: () => api.get<TrackPoint[]>(`/admin/couriers/${id}/track/`) })
  if (q.isLoading) return <Spinner />
  const pts = q.data ?? []
  if (!pts.length) return <div className="text-sm text-slate-400">Saqlangan joylashuv tarixi yo'q (saqlash muddati sozlamalarda belgilanadi).</div>
  const line = pts.map((p) => [p.latitude, p.longitude] as [number, number])
  return (
    <div>
      <p className="mb-2 text-xs text-slate-500">Oxirgi {pts.length} nuqta. Ko'rish audit jurnaliga yoziladi.</p>
      <MapContainer center={line[0]} zoom={13} className="h-[420px] rounded">
        <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap" />
        <Polyline positions={line} pathOptions={{ color: '#0284c7' }} />
        <CircleMarker center={line[0]} radius={7} pathOptions={{ color: '#16a34a', fillOpacity: 1 }} />
      </MapContainer>
    </div>
  )
}

function EditModal({ open, courier, onClose, onSaved }: { open: boolean; courier: Courier; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({
    full_name: courier.full_name,
    vehicle_type: courier.vehicle_type,
    vehicle_capacity_liters: courier.vehicle_capacity_liters?.toString() ?? '',
    max_active_orders: courier.max_active_orders?.toString() ?? '',
  })
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => api.patch(`/admin/couriers/${courier.id}/`, {
      ...form,
      vehicle_capacity_liters: form.vehicle_capacity_liters ? Number(form.vehicle_capacity_liters) : null,
      max_active_orders: form.max_active_orders ? Number(form.max_active_orders) : null,
    }),
    onSuccess: onSaved,
    onError: (e) => setError(errorMessage(e)),
  })
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal open={open} title="Kuryerni tahrirlash" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate() }} className="space-y-3">
        <Field label="To'liq ism"><Input value={form.full_name} onChange={upd('full_name')} /></Field>
        <Field label="Transport turi"><Input value={form.vehicle_type} onChange={upd('vehicle_type')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Sig'im (litr)"><Input type="number" value={form.vehicle_capacity_liters} onChange={upd('vehicle_capacity_liters')} /></Field>
          <Field label="Maks. faol buyurtma"><Input type="number" value={form.max_active_orders} onChange={upd('max_active_orders')} /></Field>
        </div>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" loading={save.isPending}>Saqlash</Button>
        </div>
      </form>
    </Modal>
  )
}
