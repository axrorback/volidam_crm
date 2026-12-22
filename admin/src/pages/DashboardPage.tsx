import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { DateRangeFilter, type RangeValue } from '../components/DateRange'
import { Card, ErrorBox, PageHeader, Spinner, StatCard } from '../components/ui'
import { api } from '../lib/api'
import { formatDuration, formatMoney } from '../lib/format'

export interface Overview {
  total_customers: number; new_customers: number; total_couriers: number; online_couriers: number; couriers_worked: number
  orders: number; completed_orders: number; cancelled_orders: number; failed_orders: number; pending_orders: number
  active_deliveries: number; revenue: string; click_revenue: string; cash_revenue: string; refunded: string
  average_delivery_seconds: number | null; inventory_warnings: number; deliveries_pending_review: number; flagged_deliveries: number
}

export default function DashboardPage() {
  const [range, setRange] = useState<RangeValue>({ preset: 'today' })
  const overview = useQuery({ queryKey: ['overview', range], queryFn: () => api.get<Overview>('/admin/analytics/overview/', { ...range }), refetchInterval: 30000 })
  const sales = useQuery({
    queryKey: ['sales-7d'],
    queryFn: () => api.get<{ series: { period: string; revenue: string; click: string; cash: string }[] }>('/admin/analytics/sales/', { preset: '7d' }),
  })
  const o = overview.data
  return (
    <div className="space-y-4">
      <PageHeader title="Boshqaruv paneli" actions={<DateRangeFilter value={range} onChange={setRange} />} />
      <ErrorBox error={overview.error} />
      {!o ? (
        <Spinner />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
            <StatCard label="Daromad" value={formatMoney(o.revenue)} hint={`Qaytarilgan: ${formatMoney(o.refunded)}`} tone="green" />
            <StatCard label="Click" value={formatMoney(o.click_revenue)} />
            <StatCard label="Naqd" value={formatMoney(o.cash_revenue)} />
            <StatCard label="Buyurtmalar" value={o.orders} hint={`Yetkazildi: ${o.completed_orders}`} />
            <StatCard label="Bekor qilingan" value={o.cancelled_orders} tone={o.cancelled_orders ? 'red' : undefined} />
            <StatCard label="Kutilayotgan" value={o.pending_orders} tone="amber" />
            <StatCard label="Faol yetkazishlar" value={o.active_deliveries} />
            <StatCard label="O'rtacha yetkazish" value={formatDuration(o.average_delivery_seconds)} />
            <StatCard label="Mijozlar" value={o.total_customers} hint={`Yangi: ${o.new_customers}`} />
            <StatCard label="Kuryerlar" value={o.total_couriers} hint={`Ishlagan: ${o.couriers_worked}`} />
            <StatCard label="Onlayn kuryerlar" value={o.online_couriers} tone="green" />
            <StatCard label="Ombor ogohlantirishlari" value={o.inventory_warnings} tone={o.inventory_warnings ? 'amber' : undefined} />
            <StatCard label="Ko'rib chiqish kutilmoqda" value={o.deliveries_pending_review} tone={o.deliveries_pending_review ? 'red' : undefined} hint="GPS nomuvofiq" />
            <StatCard label="Belgilangan yetkazishlar" value={o.flagged_deliveries} />
            <StatCard label="Muvaffaqiyatsiz" value={o.failed_orders} />
          </div>
          <Card title="Oxirgi 7 kunlik daromad">
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={(sales.data?.series ?? []).map((s) => ({ ...s, click: Number(s.click), cash: Number(s.cash) }))}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="period" fontSize={12} />
                  <YAxis fontSize={12} tickFormatter={(v) => `${Math.round(v / 1000)}k`} />
                  <Tooltip formatter={(v) => formatMoney(Number(v))} />
                  <Bar dataKey="cash" name="Naqd" stackId="a" fill="#0ea5e9" />
                  <Bar dataKey="click" name="Click" stackId="a" fill="#6366f1" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </>
      )}
    </div>
  )
}
