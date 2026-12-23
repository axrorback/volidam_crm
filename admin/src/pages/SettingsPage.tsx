import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useState, type ReactNode } from 'react'
import { Button, Card, ErrorBox, Field, Input, PageHeader, Select, Spinner } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { formatDateTime } from '../lib/format'

type Settings = Record<string, string | number | boolean | number[] | null>

interface Def { key: string; label: string; type: 'number' | 'decimal' | 'bool' | 'list' | 'select' | 'text'; hint?: string; options?: [string, string][] }

const SECTIONS: { title: string; fields: Def[] }[] = [
  { title: 'Narx va buyurtma', fields: [
    { key: 'support_phone', label: "Yordam telefoni", type: 'text', hint: 'Botlar va Mini App shu raqamni ko\'rsatadi' },
    { key: 'delivery_fee', label: "Yetkazish narxi (so'm)", type: 'decimal' },
    { key: 'free_delivery_threshold', label: 'Bepul yetkazish chegarasi', type: 'decimal', hint: "Bo'sh — bepul yetkazish yo'q" },
    { key: 'min_order_amount', label: 'Minimal buyurtma summasi', type: 'decimal' },
    { key: 'unpaid_order_ttl_minutes', label: "To'lanmagan Click buyurtma muddati (daqiqa)", type: 'number' },
    { key: 'allow_dispatch_before_click_payment', label: "Click to'lovidan oldin kuryer qidirish", type: 'bool' },
    { key: 'auto_ready_for_dispatch', label: 'Tasdiqlangan buyurtma avtomatik jo\'natishga tayyor', type: 'bool' },
  ] },
  { title: 'Kuryer taqsimlash', fields: [
    { key: 'dispatch_radii_km', label: 'Qidiruv radiuslari (km)', type: 'list', hint: 'Vergul bilan: 1, 2, 5' },
    { key: 'offer_ttl_seconds', label: 'Taklif amal qilish vaqti (soniya)', type: 'number' },
    { key: 'offer_fanout', label: 'Bir vaqtda nechta kuryerga taklif', type: 'number' },
    { key: 'assignment_accept_timeout_seconds', label: 'Admin biriktirgan buyurtmani qabul qilish muddati (s)', type: 'number' },
    { key: 'courier_location_stale_seconds', label: 'Joylashuv eskirgan deb hisoblanadi (s)', type: 'number' },
    { key: 'courier_default_capacity_liters', label: "Standart sig'im (litr)", type: 'number' },
    { key: 'courier_max_active_orders', label: 'Standart maks. faol buyurtma', type: 'number' },
    { key: 'score_weight_distance', label: "Ball: masofa og'irligi", type: 'decimal' },
    { key: 'score_weight_workload', label: "Ball: band'lik og'irligi", type: 'decimal' },
    { key: 'offline_active_order_policy', label: 'Kuryer oflayn bo\'lsa faol buyurtmalar', type: 'select', options: [['KEEP', 'Kuryerda qoladi'], ['REASSIGN', 'Qayta taqsimlanadi']] },
  ] },
  { title: 'Bir nechta buyurtmani birlashtirish', fields: [
    { key: 'batching_enabled', label: 'Birlashtirish yoqilgan', type: 'bool' },
    { key: 'batch_max_size', label: 'Maks. buyurtmalar soni', type: 'number' },
    { key: 'batch_max_point_distance_km', label: 'Nuqtalar orasidagi maks. masofa (km)', type: 'decimal' },
    { key: 'batch_max_additional_minutes', label: "Qo'shimcha vaqt chegarasi (daqiqa)", type: 'decimal' },
    { key: 'batch_max_bearing_deviation_deg', label: "Yo'nalish og'ishi (gradus)", type: 'decimal' },
    { key: 'batch_average_speed_kmh', label: "O'rtacha tezlik (km/soat)", type: 'decimal' },
  ] },
  { title: 'Yetkazishni tasdiqlash', fields: [
    { key: 'delivery_photo_required', label: 'Yetkazishda rasm majburiy', type: 'bool' },
    { key: 'delivery_location_required', label: 'Yetkazishda joylashuv tekshiriladi', type: 'bool', hint: "O'chiq bo'lsa, pastdagi masofa sozlamalari ishlamaydi" },
    { key: 'delivery_normal_threshold_m', label: 'Normal masofa (m)', type: 'number' },
    { key: 'delivery_warning_threshold_m', label: 'Ogohlantirish chegarasi (m)', type: 'number' },
    { key: 'delivery_critical_requires_review', label: 'Kritik holat admin tekshiruvini talab qiladi', type: 'bool' },
    { key: 'delivery_poor_accuracy_m', label: 'Past GPS aniqligi (m)', type: 'number' },
    { key: 'delivery_photo_max_age_seconds', label: 'Rasmning maks. yoshi (s)', type: 'number' },
  ] },
  { title: 'Joylashuv kuzatuvi', fields: [
    { key: 'location_min_interval_seconds', label: 'Yangilanish minimal oralig\'i (s)', type: 'number' },
    { key: 'location_persist_interval_seconds', label: 'Bazaga yozish oralig\'i (s)', type: 'number' },
    { key: 'location_max_accuracy_m', label: 'Qabul qilinadigan maks. noaniqlik (m)', type: 'number' },
    { key: 'location_retention_days', label: 'Tarixni saqlash (kun)', type: 'number' },
    { key: 'courier_inactive_alert_minutes', label: 'Kuryer faolsizligi ogohlantirishi (daqiqa)', type: 'number' },
  ] },
  { title: 'Ombor', fields: [{ key: 'default_low_stock_threshold', label: 'Standart "kam qoldi" chegarasi', type: 'number' }] },
]

export default function SettingsPage() {
  const q = useQuery({ queryKey: ['settings'], queryFn: () => api.get<Settings>('/admin/settings/') })
  const [form, setForm] = useState<Record<string, string | boolean>>({})
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  useEffect(() => {
    if (!q.data) return
    const f: Record<string, string | boolean> = {}
    for (const s of SECTIONS) for (const d of s.fields) {
      const v = q.data[d.key]
      f[d.key] = d.type === 'bool' ? Boolean(v) : Array.isArray(v) ? v.join(', ') : v == null ? '' : String(v)
    }
    setForm(f)
  }, [q.data])
  const save = useMutation({
    mutationFn: () => {
      const body: Settings = {}
      for (const s of SECTIONS) for (const d of s.fields) {
        const v = form[d.key]
        if (d.type === 'bool') body[d.key] = Boolean(v)
        else if (d.type === 'list') body[d.key] = String(v).split(',').map((x) => Number(x.trim())).filter((x) => !Number.isNaN(x) && x > 0)
        else if (d.type === 'select' || d.type === 'text') body[d.key] = String(v)
        else body[d.key] = v === '' ? null : String(v)
      }
      return api.patch<Settings>('/admin/settings/', body)
    },
    onSuccess: () => { setMsg({ ok: true, text: 'Saqlandi' }); q.refetch() },
    onError: (e) => setMsg({ ok: false, text: errorMessage(e) }),
  })
  if (q.isLoading) return <Spinner />
  if (!q.data) return <ErrorBox error={q.error} />
  const input = (d: Def): ReactNode => {
    const v = form[d.key]
    if (d.type === 'bool') return <label className="flex items-center gap-2 pt-1 text-sm"><input type="checkbox" checked={Boolean(v)} onChange={(e) => setForm({ ...form, [d.key]: e.target.checked })} /> Yoqilgan</label>
    if (d.type === 'select') return <Select value={String(v ?? '')} onChange={(e) => setForm({ ...form, [d.key]: e.target.value })}>{d.options!.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
    return <Input type={d.type === 'list' || d.type === 'text' ? 'text' : 'number'} step={d.type === 'decimal' ? 'any' : 1} value={String(v ?? '')} onChange={(e) => setForm({ ...form, [d.key]: e.target.value })} />
  }
  return (
    <div className="space-y-4">
      <PageHeader title="Tizim sozlamalari" actions={<Button loading={save.isPending} onClick={() => save.mutate()}>Saqlash</Button>} />
      {msg && <div className={msg.ok ? 'text-sm text-emerald-700' : 'text-sm text-red-600'}>{msg.text}</div>}
      <p className="text-xs text-slate-500">Oxirgi o'zgarish: {formatDateTime(q.data.updated_at as string)} · Har bir o'zgarish audit jurnaliga yoziladi.</p>
      {SECTIONS.map((s) => (
        <Card key={s.title} title={s.title}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {s.fields.map((d) => <Field key={d.key} label={d.label} hint={d.hint}>{input(d)}</Field>)}
          </div>
        </Card>
      ))}
    </div>
  )
}
