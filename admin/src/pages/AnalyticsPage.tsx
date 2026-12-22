import { useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { DateRangeFilter, type RangeValue } from '../components/DateRange'
import { Button, Card, ErrorBox, PageHeader, Select, Spinner, StatCard, Table, Tabs } from '../components/ui'
import { api, downloadFile } from '../lib/api'
import { formatDuration, formatMoney } from '../lib/format'

type Tab = 'sales' | 'couriers' | 'customers' | 'inventory'

interface Sales {
  total_revenue: string; order_count: number; average_order_value: string
  series: { period: string; revenue: string; orders: number; click: string; cash: string }[]
  by_payment_method: { method: string; revenue: string; count: number }[]
  by_product: { name: string; quantity: number; revenue: string }[]
  by_category: { category: string; quantity: number; revenue: string }[]
}
interface CourierRow {
  courier_id: string; full_name: string; phone: string; is_online: boolean; delivered: number; failed: number; cash_collected: string
  accepted: number; rejected: number; expired: number; acceptance_rate: number | null; working_seconds: number; average_delivery_seconds: number | null
}
interface Customers {
  total_customers: number; new_customers: number; active_customers: number; returning_customers: number
  average_orders_per_customer: number; average_lifetime_value: string
  top_customers: { customer_id: string; full_name: string; orders: number; spent: string }[]
}
interface Inventory {
  stock: { product_id: string; name: string; quantity: number; reserved: number; available: number }[]
  movements: { movement_type: string; count: number; quantity: number }[]
  best_sellers: { product_name: string; qty: number }[]
  low_stock: { stock_id: string; product: string; warehouse: string; available: number }[]
  warehouses: { warehouse: string; orders: number; delivered: number }[]
}

// Colours: one hue per series, consistent across charts.
const C = { revenue: '#0284c7', click: '#7c3aed', cash: '#059669', orders: '#d97706' }

export default function AnalyticsPage() {
  const [tab, setTab] = useState<Tab>('sales')
  const [range, setRange] = useState<RangeValue>({ preset: '30d' })
  const exportFile = (report: string, fmt: 'csv' | 'xlsx', extra: Record<string, unknown> = {}) =>
    downloadFile(`/admin/analytics/${report}/`, { ...range, ...extra, export: fmt }, `${report}-${range.preset}.${fmt}`)
  return (
    <div className="space-y-4">
      <PageHeader title="Analitika" actions={<DateRangeFilter value={range} onChange={setRange} />} />
      <Tabs<Tab> value={tab} onChange={setTab} tabs={[{ value: 'sales', label: 'Savdo' }, { value: 'couriers', label: 'Kuryerlar' }, { value: 'customers', label: 'Mijozlar' }, { value: 'inventory', label: 'Ombor' }]} />
      {tab === 'sales' && <SalesTab range={range} onExport={exportFile} />}
      {tab === 'couriers' && <CouriersTab range={range} onExport={exportFile} />}
      {tab === 'customers' && <CustomersTab range={range} />}
      {tab === 'inventory' && <InventoryTab range={range} onExport={exportFile} />}
    </div>
  )
}

type ExportFn = (report: string, fmt: 'csv' | 'xlsx', extra?: Record<string, unknown>) => Promise<void>
const ExportButtons = ({ onClick }: { onClick: (fmt: 'csv' | 'xlsx') => void }) => (
  <div className="flex gap-2">
    <Button variant="secondary" onClick={() => onClick('csv')}><Download className="h-4 w-4" /> CSV</Button>
    <Button variant="secondary" onClick={() => onClick('xlsx')}><Download className="h-4 w-4" /> Excel</Button>
  </div>
)

function SalesTab({ range, onExport }: { range: RangeValue; onExport: ExportFn }) {
  const [granularity, setGranularity] = useState('day')
  const q = useQuery({ queryKey: ['an-sales', range, granularity], queryFn: () => api.get<Sales>('/admin/analytics/sales/', { ...range, granularity }) })
  if (q.isLoading) return <Spinner />
  if (!q.data) return <ErrorBox error={q.error} />
  const d = q.data
  const series = d.series.map((s) => ({ ...s, revenue: Number(s.revenue), click: Number(s.click), cash: Number(s.cash) }))
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <StatCard label="Tushum (to'langan)" value={formatMoney(d.total_revenue)} />
        <StatCard label="Buyurtmalar" value={d.order_count} />
        <StatCard label="O'rtacha chek" value={formatMoney(d.average_order_value)} />
      </div>
      <Card title="Tushum dinamikasi" actions={
        <div className="flex gap-2">
          <Select value={granularity} onChange={(e) => setGranularity(e.target.value)} className="w-32" aria-label="Davriylik">
            <option value="day">Kunlik</option><option value="week">Haftalik</option><option value="month">Oylik</option>
          </Select>
          <ExportButtons onClick={(f) => onExport('sales', f, { granularity })} />
        </div>
      }>
        <div className="h-72">
          <ResponsiveContainer>
            <BarChart data={series}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="period" fontSize={12} />
              <YAxis fontSize={12} tickFormatter={(v: number) => (v >= 1e6 ? `${v / 1e6}M` : v >= 1e3 ? `${v / 1e3}k` : String(v))} />
              <Tooltip formatter={(v) => formatMoney(Number(v))} />
              <Legend />
              <Bar dataKey="click" name="Click" stackId="a" fill={C.click} />
              <Bar dataKey="cash" name="Naqd" stackId="a" fill={C.cash} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card title="Mahsulotlar bo'yicha">
          <Table rows={d.by_product} rowKey={(r) => r.name} columns={[
            { key: 'n', header: 'Mahsulot', render: (r) => r.name },
            { key: 'q', header: 'Soni', render: (r) => r.quantity, className: 'text-right' },
            { key: 'r', header: 'Tushum', render: (r) => formatMoney(r.revenue), className: 'text-right' },
          ]} />
        </Card>
        <Card title="Kategoriyalar va to'lov usullari">
          <Table rows={d.by_category} rowKey={(r) => r.category} columns={[
            { key: 'c', header: 'Kategoriya', render: (r) => r.category },
            { key: 'q', header: 'Soni', render: (r) => r.quantity, className: 'text-right' },
            { key: 'r', header: 'Tushum', render: (r) => formatMoney(r.revenue), className: 'text-right' },
          ]} />
          <div className="mt-3 grid grid-cols-2 gap-2">
            {d.by_payment_method.map((m) => <StatCard key={m.method} label={m.method === 'CASH' ? 'Naqd' : 'Click'} value={formatMoney(m.revenue)} hint={`${m.count} ta to'lov`} />)}
          </div>
        </Card>
      </div>
    </div>
  )
}

function CouriersTab({ range, onExport }: { range: RangeValue; onExport: ExportFn }) {
  const q = useQuery({ queryKey: ['an-couriers', range], queryFn: () => api.get<{ couriers: CourierRow[] }>('/admin/analytics/couriers/', { ...range }) })
  const rows = q.data?.couriers ?? []
  return (
    <div className="space-y-4">
      <Card title="Eng ko'p yetkazgan kuryerlar">
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={rows.slice(0, 10)} layout="vertical" margin={{ left: 40 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" fontSize={12} allowDecimals={false} />
              <YAxis type="category" dataKey="full_name" fontSize={12} width={120} />
              <Tooltip />
              <Bar dataKey="delivered" name="Yetkazilgan" fill={C.revenue} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card title="Kuryerlar samaradorligi" actions={<ExportButtons onClick={(f) => onExport('couriers', f)} />}>
        <Table loading={q.isLoading} rows={rows} rowKey={(r) => r.courier_id} columns={[
          { key: 'n', header: 'Kuryer', render: (r) => r.full_name },
          { key: 'd', header: 'Yetkazgan', render: (r) => r.delivered, className: 'text-right' },
          { key: 'f', header: 'Muvaffaqiyatsiz', render: (r) => r.failed, className: 'text-right' },
          { key: 'a', header: 'Qabul darajasi', render: (r) => (r.acceptance_rate != null ? `${Math.round(r.acceptance_rate * 100)}%` : '—'), className: 'text-right' },
          { key: 'o', header: 'Takliflar q/r/o', render: (r) => `${r.accepted}/${r.rejected}/${r.expired}` },
          { key: 'w', header: 'Ish vaqti', render: (r) => formatDuration(r.working_seconds) },
          { key: 't', header: "O'rtacha yetkazish", render: (r) => formatDuration(r.average_delivery_seconds) },
          { key: 'c', header: 'Naqd', render: (r) => formatMoney(r.cash_collected), className: 'text-right' },
        ]} />
      </Card>
    </div>
  )
}

function CustomersTab({ range }: { range: RangeValue }) {
  const q = useQuery({ queryKey: ['an-customers', range], queryFn: () => api.get<Customers>('/admin/analytics/customers/', { ...range }) })
  if (q.isLoading) return <Spinner />
  if (!q.data) return <ErrorBox error={q.error} />
  const d = q.data
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Jami mijozlar" value={d.total_customers} />
        <StatCard label="Yangi" value={d.new_customers} />
        <StatCard label="Faol (davrda)" value={d.active_customers} />
        <StatCard label="Qaytgan" value={d.returning_customers} />
        <StatCard label="O'rtacha buyurtma soni" value={d.average_orders_per_customer} />
        <StatCard label="O'rtacha LTV" value={formatMoney(d.average_lifetime_value)} />
      </div>
      <Card title="Eng faol mijozlar">
        <Table rows={d.top_customers} rowKey={(r) => r.customer_id} columns={[
          { key: 'n', header: 'Mijoz', render: (r) => r.full_name },
          { key: 'o', header: 'Buyurtmalar', render: (r) => r.orders, className: 'text-right' },
          { key: 's', header: 'Jami xarid', render: (r) => formatMoney(r.spent), className: 'text-right' },
        ]} />
      </Card>
    </div>
  )
}

function InventoryTab({ range, onExport }: { range: RangeValue; onExport: ExportFn }) {
  const q = useQuery({ queryKey: ['an-inventory', range], queryFn: () => api.get<Inventory>('/admin/analytics/inventory/', { ...range }) })
  if (q.isLoading) return <Spinner />
  if (!q.data) return <ErrorBox error={q.error} />
  const d = q.data
  return (
    <div className="space-y-4">
      <Card title="Mahsulot qoldiqlari" actions={<ExportButtons onClick={(f) => onExport('inventory', f)} />}>
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={d.stock}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" fontSize={11} />
              <YAxis fontSize={12} allowDecimals={false} />
              <Tooltip />
              <Legend />
              <Bar dataKey="available" name="Mavjud" stackId="s" fill={C.cash} />
              <Bar dataKey="reserved" name="Band" stackId="s" fill={C.orders} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Kam qolgan">
          <Table rows={d.low_stock} rowKey={(r) => r.stock_id} columns={[
            { key: 'p', header: 'Mahsulot', render: (r) => r.product },
            { key: 'w', header: 'Ombor', render: (r) => r.warehouse },
            { key: 'a', header: 'Mavjud', render: (r) => <span className="text-red-600">{r.available}</span>, className: 'text-right' },
          ]} />
        </Card>
        <Card title="Eng ko'p sotilgan">
          <Table rows={d.best_sellers} rowKey={(r) => r.product_name} columns={[
            { key: 'p', header: 'Mahsulot', render: (r) => r.product_name },
            { key: 'q', header: 'Soni', render: (r) => r.qty, className: 'text-right' },
          ]} />
        </Card>
        <Card title="Omborlar bo'yicha buyurtmalar">
          <Table rows={d.warehouses} rowKey={(r) => r.warehouse} columns={[
            { key: 'w', header: 'Ombor', render: (r) => r.warehouse },
            { key: 'o', header: 'Buyurtma', render: (r) => r.orders, className: 'text-right' },
            { key: 'd', header: 'Yetkazilgan', render: (r) => r.delivered, className: 'text-right' },
          ]} />
        </Card>
      </div>
    </div>
  )
}

