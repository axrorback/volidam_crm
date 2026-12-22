import { useQuery } from '@tanstack/react-query'
import L from 'leaflet'
import { useEffect, useMemo, useState } from 'react'
import { MapContainer, Marker, Popup, TileLayer } from 'react-leaflet'
import { Link } from 'react-router-dom'
import { Badge, Card, PageHeader, Select, StatusBadge } from '../components/ui'
import { api } from '../lib/api'
import { formatDateTime, formatMoney, ORDER_STATUS_LABELS } from '../lib/format'
import { useSocket, type WsEvent } from '../lib/ws'
import type { LiveCourier, LiveOrder } from '../types'

const dot = (color: string, size = 14) =>
  L.divIcon({ className: '', html: `<span style="display:block;width:${size}px;height:${size}px;border-radius:9999px;background:${color};border:2px solid white;box-shadow:0 0 0 1px rgba(0,0,0,.3)"></span>`, iconSize: [size, size] })
const ICONS = { AVAILABLE: dot('#16a34a', 16), BUSY: dot('#f59e0b', 16), STALE: dot('#94a3b8', 16), ORDER: dot('#0284c7', 12), FLAG: dot('#dc2626', 12) }

interface Snapshot { couriers: LiveCourier[]; orders: LiveOrder[] }

export default function LiveMapPage() {
  const [couriers, setCouriers] = useState<Record<string, LiveCourier>>({})
  const [orders, setOrders] = useState<Record<string, LiveOrder>>({})
  const [availability, setAvailability] = useState('')
  const [status, setStatus] = useState('')
  const [alerts, setAlerts] = useState<{ title: string; body: string; at: string }[]>([])

  const load = (s: Snapshot) => {
    setCouriers(Object.fromEntries(s.couriers.map((c) => [c.courier_id, c])))
    setOrders(Object.fromEntries(s.orders.map((o) => [o.order_id, o])))
  }
  const snapshot = useQuery({ queryKey: ['live'], queryFn: () => api.get<Snapshot>('/admin/live/') })
  useEffect(() => {
    if (snapshot.data) load(snapshot.data)
  }, [snapshot.data])

  const onEvent = (e: WsEvent) => {
    const p = e.payload as Record<string, unknown>
    if (e.type === 'live.snapshot') load(p as unknown as Snapshot)
    else if (e.type === 'courier.location') {
      const id = p.courier_id as string
      setCouriers((prev) => ({ ...prev, [id]: { ...(prev[id] ?? { courier_id: id, full_name: '…', phone: '', active_orders: 0, availability: 'AVAILABLE' }), location: { latitude: p.latitude as number, longitude: p.longitude as number, accuracy: p.accuracy as number, recorded_at: p.recorded_at as string }, location_stale: false } }))
    } else if (e.type === 'courier.offline') {
      setCouriers((prev) => {
        const next = { ...prev }
        delete next[p.courier_id as string]
        return next
      })
    } else if (e.type === 'courier.online' || e.type === 'order.created') void snapshot.refetch()
    else if (e.type === 'order.status') {
      const id = p.order_id as string
      const st = p.new_status as LiveOrder['status']
      if (['DELIVERED', 'CANCELLED', 'RETURNED', 'FAILED_DELIVERY'].includes(st)) {
        setOrders((prev) => {
          const next = { ...prev }
          delete next[id]
          return next
        })
      } else void snapshot.refetch()
    } else if (e.type === 'admin.alert' || e.type === 'delivery.discrepancy') {
      const title = (p.title as string) ?? 'GPS nomuvofiqligi'
      const body = (p.body as string) ?? `${p.order_number}: ${Math.round(p.distance_m as number)} m`
      setAlerts((a) => [{ title, body, at: new Date().toISOString() }, ...a].slice(0, 20))
    }
  }
  const { connected } = useSocket('/ws/admin/live/', onEvent, () => snapshot.refetch())

  const visibleCouriers = useMemo(() => Object.values(couriers).filter((c) => c.location && (!availability || c.availability === availability)), [couriers, availability])
  const visibleOrders = useMemo(() => Object.values(orders).filter((o) => !status || o.status === status), [orders, status])
  const center: [number, number] = visibleCouriers[0]?.location ? [visibleCouriers[0].location.latitude, visibleCouriers[0].location.longitude] : [41.3111, 69.2797]

  return (
    <div className="flex h-full flex-col gap-4">
      <PageHeader
        title="Jonli xarita"
        actions={
          <>
            <Badge tone={connected ? 'green' : 'red'}>{connected ? 'Ulangan' : 'Ulanmoqda…'}</Badge>
            <Select value={availability} onChange={(e) => setAvailability(e.target.value)} className="w-40" aria-label="Kuryer holati">
              <option value="">Barcha kuryerlar</option>
              <option value="AVAILABLE">Bo'sh</option>
              <option value="BUSY">Band</option>
            </Select>
            <Select value={status} onChange={(e) => setStatus(e.target.value)} className="w-48" aria-label="Buyurtma holati">
              <option value="">Barcha buyurtmalar</option>
              {['READY_FOR_DISPATCH', 'ASSIGNED', 'ACCEPTED', 'PICKED_UP', 'ON_THE_WAY'].map((s) => (
                <option key={s} value={s}>{ORDER_STATUS_LABELS[s]}</option>
              ))}
            </Select>
          </>
        }
      />
      <div className="grid min-h-[560px] flex-1 grid-cols-1 gap-4 xl:grid-cols-[1fr_320px]">
        <div className="min-h-[520px] overflow-hidden rounded-lg border">
          <MapContainer center={center} zoom={12} scrollWheelZoom>
            <TileLayer attribution="&copy; OpenStreetMap" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
            {visibleCouriers.map((c) => (
              <Marker key={c.courier_id} position={[c.location!.latitude, c.location!.longitude]} icon={c.location_stale ? ICONS.STALE : ICONS[c.availability]}>
                <Popup>
                  <div className="space-y-1 text-sm">
                    <Link to={`/couriers/${c.courier_id}`} className="font-semibold text-sky-700">{c.full_name}</Link>
                    <div>{c.phone}</div>
                    <div>Faol buyurtmalar: {c.active_orders}</div>
                    <div className="text-xs text-slate-500">{formatDateTime(c.location!.recorded_at)}</div>
                  </div>
                </Popup>
              </Marker>
            ))}
            {visibleOrders.map((o) => (
              <Marker key={o.order_id} position={[o.destination.latitude, o.destination.longitude]} icon={o.is_flagged ? ICONS.FLAG : ICONS.ORDER}>
                <Popup>
                  <div className="space-y-1 text-sm">
                    <Link to={`/orders/${o.order_id}`} className="font-semibold text-sky-700">{o.order_number}</Link>
                    <div><StatusBadge status={o.status} /></div>
                    <div>{formatMoney(o.total_amount)}</div>
                    <div>{o.courier_name ?? 'Kuryer biriktirilmagan'}</div>
                  </div>
                </Popup>
              </Marker>
            ))}
          </MapContainer>
        </div>
        <div className="space-y-4">
          <Card title={`Onlayn kuryerlar (${Object.keys(couriers).length})`}>
            <ul className="max-h-72 space-y-1 overflow-y-auto text-sm">
              {Object.values(couriers).map((c) => (
                <li key={c.courier_id} className="flex items-center justify-between">
                  <Link to={`/couriers/${c.courier_id}`} className="text-sky-700">{c.full_name}</Link>
                  <Badge tone={c.location_stale ? 'slate' : c.availability === 'BUSY' ? 'amber' : 'green'}>{c.location_stale ? 'GPS yo‘q' : c.availability === 'BUSY' ? `Band (${c.active_orders})` : "Bo'sh"}</Badge>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Ogohlantirishlar">
            <ul className="max-h-72 space-y-2 overflow-y-auto text-sm">
              {alerts.map((a, i) => (
                <li key={i} className="rounded border border-red-100 bg-red-50 px-2 py-1">
                  <div className="font-medium text-red-700">{a.title}</div>
                  <div>{a.body}</div>
                </li>
              ))}
              {!alerts.length && <li className="text-slate-400">Hozircha yo'q</li>}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
