import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Pagination, Select, Table, Tabs } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { Paginated, Product, Stock, StockMovement, Warehouse } from '../types'

const MOVEMENT_LABELS: Record<string, string> = {
  RECEIVE: 'Kirim', RESERVE: 'Band qilish', RELEASE: 'Bandni bekor qilish', ISSUE: 'Chiqim (buyurtma)', RETURN: 'Qaytarish',
  ADJUST: 'Tuzatish', DAMAGE: 'Shikastlangan', MANUAL_ISSUE: "Qo'lda chiqim",
}
const OPERATIONS = [
  ['RECEIVE', "Kirim (qo'shish)"], ['ADJUST', "Tuzatish (aniq miqdor o'rnatish)"], ['DAMAGE', 'Shikastlangan (ayirish)'],
  ['MANUAL_ISSUE', "Qo'lda chiqim (ayirish)"], ['RETURN', 'Qaytarish (qo\'shish)'],
] as const

type Tab = 'stock' | 'movements' | 'warehouses'

export default function InventoryPage() {
  const [tab, setTab] = useState<Tab>('stock')
  const warehouses = useQuery({ queryKey: ['warehouses'], queryFn: () => api.get<Paginated<Warehouse>>('/admin/warehouses/', { page_size: 100 }) })
  return (
    <div>
      <PageHeader title="Ombor" />
      <div className="mb-3"><Tabs<Tab> value={tab} onChange={setTab} tabs={[{ value: 'stock', label: 'Qoldiqlar' }, { value: 'movements', label: 'Harakatlar' }, { value: 'warehouses', label: 'Omborlar' }]} /></div>
      {tab === 'stock' && <StockTab warehouses={warehouses.data?.results ?? []} />}
      {tab === 'movements' && <MovementsTab warehouses={warehouses.data?.results ?? []} />}
      {tab === 'warehouses' && <WarehousesTab rows={warehouses.data?.results} loading={warehouses.isLoading} />}
    </div>
  )
}

function StockTab({ warehouses }: { warehouses: Warehouse[] }) {
  const [warehouse, setWarehouse] = useState('')
  const [page, setPage] = useState(1)
  const [op, setOp] = useState(false)
  const [threshold, setThreshold] = useState<Stock | null>(null)
  const q = useQuery({ queryKey: ['stocks', warehouse, page], queryFn: () => api.get<Paginated<Stock>>('/admin/stocks/', { warehouse: warehouse || undefined, page }) })
  return (
    <Card actions={<Button onClick={() => setOp(true)}><Plus className="h-4 w-4" /> Ombor amaliyoti</Button>}>
      <Select value={warehouse} onChange={(e) => { setWarehouse(e.target.value); setPage(1) }} className="mb-3 w-56" aria-label="Ombor">
        <option value="">Barcha omborlar</option>
        {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
      </Select>
      <ErrorBox error={q.error} />
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        onRowClick={setThreshold}
        columns={[
          { key: 'p', header: 'Mahsulot', render: (r) => <div className="font-medium">{r.product_name}<div className="text-xs text-slate-500">{r.product_sku}</div></div> },
          { key: 'w', header: 'Ombor', render: (r) => r.warehouse_name },
          { key: 'q', header: 'Jami', render: (r) => r.quantity, className: 'text-right' },
          { key: 'r', header: 'Band', render: (r) => r.reserved, className: 'text-right' },
          { key: 'a', header: 'Mavjud', render: (r) => <span className="font-semibold">{r.available}</span>, className: 'text-right' },
          { key: 't', header: 'Chegara', render: (r) => r.low_stock_threshold ?? 'standart', className: 'text-right' },
          { key: 'l', header: '', render: (r) => r.is_low && <Badge tone="red">Kam qoldi</Badge> },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      {op && <OperationModal warehouses={warehouses} onClose={() => setOp(false)} onDone={() => { setOp(false); q.refetch() }} />}
      {threshold && <ThresholdModal stock={threshold} onClose={() => setThreshold(null)} onDone={() => { setThreshold(null); q.refetch() }} />}
    </Card>
  )
}

function OperationModal({ warehouses, onClose, onDone }: { warehouses: Warehouse[]; onClose: () => void; onDone: () => void }) {
  const qc = useQueryClient()
  const products = useQuery({ queryKey: ['admin-products-all'], queryFn: () => api.get<Paginated<Product>>('/admin/products/', { page_size: 200 }) })
  const [form, setForm] = useState({ warehouse: warehouses[0]?.id ?? '', product: '', operation: 'RECEIVE', quantity: '', note: '' })
  const [error, setError] = useState<string | null>(null)
  const run = useMutation({
    mutationFn: () => api.post('/admin/stocks/operation/', { ...form, quantity: Number(form.quantity) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['stock-movements'] }); onDone() },
    onError: (e) => setError(errorMessage(e)),
  })
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  const submit = (e: FormEvent) => { e.preventDefault(); setError(null); run.mutate() }
  return (
    <Modal open title="Ombor amaliyoti" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <Field label="Ombor"><Select required value={form.warehouse} onChange={upd('warehouse')}>{warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</Select></Field>
        <Field label="Mahsulot">
          <Select required value={form.product} onChange={upd('product')}>
            <option value="">Tanlang…</option>
            {products.data?.results.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>)}
          </Select>
        </Field>
        <Field label="Amaliyot"><Select value={form.operation} onChange={upd('operation')}>{OPERATIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
        <Field label={form.operation === 'ADJUST' ? 'Yangi umumiy miqdor' : 'Miqdor'}><Input required type="number" min={0} value={form.quantity} onChange={upd('quantity')} /></Field>
        <Field label="Izoh"><Input value={form.note} onChange={upd('note')} /></Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" loading={run.isPending}>Bajarish</Button>
        </div>
      </form>
    </Modal>
  )
}

function ThresholdModal({ stock, onClose, onDone }: { stock: Stock; onClose: () => void; onDone: () => void }) {
  const [value, setValue] = useState(stock.low_stock_threshold?.toString() ?? '')
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => api.patch(`/admin/stocks/${stock.id}/`, { low_stock_threshold: value === '' ? null : Number(value) }),
    onSuccess: onDone,
    onError: (e) => setError(errorMessage(e)),
  })
  return (
    <Modal open title={`${stock.product_name} — ${stock.warehouse_name}`} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate() }} className="space-y-3">
        <Field label="Kam qoldi chegarasi" hint="Bo'sh qolsa — tizim sozlamasidagi standart qiymat"><Input type="number" min={0} value={value} onChange={(e) => setValue(e.target.value)} /></Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <div className="flex justify-end"><Button type="submit" loading={save.isPending}>Saqlash</Button></div>
      </form>
    </Modal>
  )
}

function MovementsTab({ warehouses }: { warehouses: Warehouse[] }) {
  const [warehouse, setWarehouse] = useState('')
  const [type, setType] = useState('')
  const [page, setPage] = useState(1)
  const q = useQuery({ queryKey: ['stock-movements', warehouse, type, page], queryFn: () => api.get<Paginated<StockMovement>>('/admin/stocks/movements/', { warehouse: warehouse || undefined, type: type || undefined, page }) })
  return (
    <Card>
      <div className="mb-3 flex gap-2">
        <Select value={warehouse} onChange={(e) => { setWarehouse(e.target.value); setPage(1) }} className="w-56" aria-label="Ombor">
          <option value="">Barcha omborlar</option>
          {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </Select>
        <Select value={type} onChange={(e) => { setType(e.target.value); setPage(1) }} className="w-56" aria-label="Turi">
          <option value="">Barcha turlar</option>
          {Object.entries(MOVEMENT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
      </div>
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        columns={[
          { key: 'd', header: 'Sana', render: (r) => formatDateTime(r.created_at) },
          { key: 't', header: 'Turi', render: (r) => MOVEMENT_LABELS[r.movement_type] ?? r.movement_type },
          { key: 'p', header: 'Mahsulot', render: (r) => r.product_name },
          { key: 'w', header: 'Ombor', render: (r) => r.warehouse_name },
          { key: 'q', header: 'Miqdor Δ', render: (r) => <span className={r.quantity_delta < 0 ? 'text-red-600' : r.quantity_delta > 0 ? 'text-emerald-700' : ''}>{r.quantity_delta > 0 ? '+' : ''}{r.quantity_delta}</span>, className: 'text-right' },
          { key: 'r', header: 'Band Δ', render: (r) => r.reserved_delta, className: 'text-right' },
          { key: 'a', header: 'Keyin (jami/band)', render: (r) => `${r.quantity_after} / ${r.reserved_after}`, className: 'text-right' },
          { key: 'o', header: 'Buyurtma', render: (r) => r.order_number ?? '—' },
          { key: 'u', header: 'Kim', render: (r) => r.actor_name ?? 'Tizim' },
          { key: 'n', header: 'Izoh', render: (r) => r.note },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
    </Card>
  )
}

function WarehousesTab({ rows, loading }: { rows: Warehouse[] | undefined; loading: boolean }) {
  const qc = useQueryClient()
  const [editing, setEditing] = useState<Warehouse | 'new' | null>(null)
  return (
    <Card actions={<Button onClick={() => setEditing('new')}><Plus className="h-4 w-4" /> Ombor</Button>}>
      <Table
        loading={loading}
        rows={rows}
        rowKey={(r) => r.id}
        onRowClick={setEditing}
        columns={[
          { key: 'n', header: 'Nomi', render: (r) => <div className="font-medium">{r.name}<div className="text-xs text-slate-500">{r.code}</div></div> },
          { key: 'a', header: 'Manzil', render: (r) => r.address },
          { key: 'c', header: 'Koordinata', render: (r) => `${r.latitude.toFixed(5)}, ${r.longitude.toFixed(5)}` },
          { key: 'p', header: 'Olib ketish kerak', render: (r) => (r.requires_pickup ? 'Ha' : "Yo'q") },
          { key: 's', header: 'Holat', render: (r) => (r.is_active ? <Badge tone="green">Faol</Badge> : <Badge>Nofaol</Badge>) },
        ]}
      />
      {editing && <WarehouseModal warehouse={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); qc.invalidateQueries({ queryKey: ['warehouses'] }) }} />}
    </Card>
  )
}

function WarehouseModal({ warehouse, onClose, onDone }: { warehouse: Warehouse | null; onClose: () => void; onDone: () => void }) {
  const [form, setForm] = useState({
    name: warehouse?.name ?? '', code: warehouse?.code ?? '', address: warehouse?.address ?? '', phone: warehouse?.phone ?? '',
    latitude: warehouse?.latitude.toString() ?? '', longitude: warehouse?.longitude.toString() ?? '',
    is_active: warehouse?.is_active ?? true, requires_pickup: warehouse?.requires_pickup ?? true,
  })
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => {
      const body = { ...form, latitude: Number(form.latitude), longitude: Number(form.longitude) }
      return warehouse ? api.patch(`/admin/warehouses/${warehouse.id}/`, body) : api.post('/admin/warehouses/', body)
    },
    onSuccess: onDone,
    onError: (e) => setError(errorMessage(e)),
  })
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal open title={warehouse ? 'Omborni tahrirlash' : 'Yangi ombor'} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); setError(null); save.mutate() }} className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Nomi"><Input required value={form.name} onChange={upd('name')} /></Field>
          <Field label="Kod"><Input required value={form.code} onChange={upd('code')} /></Field>
        </div>
        <Field label="Manzil"><Input value={form.address} onChange={upd('address')} /></Field>
        <Field label="Telefon"><Input value={form.phone} onChange={upd('phone')} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Kenglik (lat)"><Input required type="number" step="any" value={form.latitude} onChange={upd('latitude')} /></Field>
          <Field label="Uzunlik (lng)"><Input required type="number" step="any" value={form.longitude} onChange={upd('longitude')} /></Field>
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Faol</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.requires_pickup} onChange={(e) => setForm({ ...form, requires_pickup: e.target.checked })} /> Kuryer mahsulotni shu ombordan olib ketadi</label>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <div className="flex justify-end"><Button type="submit" loading={save.isPending}>Saqlash</Button></div>
      </form>
    </Modal>
  )
}
