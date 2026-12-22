import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Badge, Button, Card, Field, Input, Modal, PageHeader, Pagination, Select, Table, Tabs, Textarea } from '../components/ui'
import { api, errorMessage, toFormData } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { Advertisement, Broadcast, Paginated } from '../types'

const AD_AUDIENCE: Record<string, string> = {
  ALL_CUSTOMERS: 'Barcha mijozlar', SELECTED_CUSTOMERS: 'Tanlangan mijozlar', ALL_COURIERS: 'Barcha kuryerlar',
  SELECTED_COURIERS: 'Tanlangan kuryerlar', EVERYONE: 'Hamma',
}
const TARGET: Record<string, string> = { NONE: 'Yo\'q', URL: 'Havola (URL)', SCREEN: 'Ilova ekrani', PRODUCT: 'Mahsulot', CATEGORY: 'Kategoriya' }
const BC_AUDIENCE: Record<string, string> = { CUSTOMERS: 'Mijozlar', COURIERS: 'Kuryerlar', EVERYONE: 'Hamma', SELECTED: 'Tanlangan foydalanuvchilar' }
const BC_STATUS: Record<string, [string, 'green' | 'amber' | 'red' | 'slate' | 'blue']> = {
  DRAFT: ['Qoralama', 'slate'], SCHEDULED: ['Rejalashtirilgan', 'blue'], SENDING: ['Yuborilmoqda', 'amber'],
  SENT: ['Yuborildi', 'green'], FAILED: ['Xato', 'red'], CANCELLED: ['Bekor qilindi', 'slate'],
}
const toLocalInput = (v: string | null) => {
  if (!v) return ''
  const d = new Date(v)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
const fromLocalInput = (v: string) => (v ? new Date(v).toISOString() : undefined)
const parseIds = (s: string) => s.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean)

export default function MarketingPage() {
  const [tab, setTab] = useState<'ads' | 'broadcasts'>('ads')
  return (
    <div>
      <PageHeader title="Reklama va xabarlar" />
      <div className="mb-3"><Tabs value={tab} onChange={setTab} tabs={[{ value: 'ads', label: 'Bannerlar' }, { value: 'broadcasts', label: 'Push xabarlar' }]} /></div>
      {tab === 'ads' ? <Ads /> : <Broadcasts />}
    </div>
  )
}

function Ads() {
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState<Advertisement | 'new' | null>(null)
  const q = useQuery({ queryKey: ['ads', page], queryFn: () => api.get<Paginated<Advertisement>>('/admin/advertisements/', { page }) })
  return (
    <Card actions={<Button onClick={() => setEditing('new')}><Plus className="h-4 w-4" /> Banner</Button>}>
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        onRowClick={setEditing}
        columns={[
          { key: 'i', header: '', render: (r) => (r.image ? <img src={r.image} alt="" className="h-10 w-20 rounded object-cover" /> : null) },
          { key: 't', header: 'Sarlavha', render: (r) => <span className="font-medium">{r.title}</span> },
          { key: 'a', header: 'Auditoriya', render: (r) => AD_AUDIENCE[r.audience] ?? r.audience },
          { key: 'p', header: 'Davr', render: (r) => `${formatDateTime(r.starts_at)} — ${formatDateTime(r.ends_at)}` },
          { key: 's', header: "Ko'rish / bosish", render: (r) => `${r.impressions} / ${r.clicks}`, className: 'text-right' },
          { key: 'x', header: 'Holat', render: (r) => (r.is_active ? <Badge tone="green">Faol</Badge> : <Badge>Nofaol</Badge>) },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      {editing && <AdModal ad={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); q.refetch() }} />}
    </Card>
  )
}

function AdModal({ ad, onClose, onDone }: { ad: Advertisement | null; onClose: () => void; onDone: () => void }) {
  const [form, setForm] = useState({
    title: ad?.title ?? '', description: ad?.description ?? '', target_type: ad?.target_type ?? 'NONE', target_value: ad?.target_value ?? '',
    starts_at: toLocalInput(ad?.starts_at ?? null), ends_at: toLocalInput(ad?.ends_at ?? null), audience: ad?.audience ?? 'ALL_CUSTOMERS',
    selected_users: (ad?.selected_users ?? []).join(', '), priority: String(ad?.priority ?? 0), is_active: ad?.is_active ?? true,
  })
  const [image, setImage] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => {
      const body = toFormData({
        ...form, starts_at: fromLocalInput(form.starts_at), ends_at: fromLocalInput(form.ends_at),
        selected_users: form.audience.startsWith('SELECTED') ? parseIds(form.selected_users) : undefined, image: image ?? undefined,
      })
      return ad ? api.patch(`/admin/advertisements/${ad.id}/`, body) : api.post('/admin/advertisements/', body)
    },
    onSuccess: onDone,
    onError: (e) => setError(errorMessage(e)),
  })
  const remove = useMutation({ mutationFn: () => api.delete(`/admin/advertisements/${ad!.id}/`), onSuccess: onDone })
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal open wide title={ad ? 'Bannerni tahrirlash' : 'Yangi banner'} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); setError(null); save.mutate() }} className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <Field label="Sarlavha"><Input required value={form.title} onChange={upd('title')} /></Field>
        <Field label="Rasm" hint={ad ? "Bo'sh qolsa — eski rasm qoladi" : undefined}><Input type="file" accept="image/*" required={!ad} onChange={(e) => setImage(e.target.files?.[0] ?? null)} /></Field>
        <div className="md:col-span-2"><Field label="Tavsif"><Textarea value={form.description} onChange={upd('description')} /></Field></div>
        <Field label="Bosilganda"><Select value={form.target_type} onChange={upd('target_type')}>{Object.entries(TARGET).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Manzil qiymati" hint="URL, ekran nomi yoki mahsulot/kategoriya ID"><Input value={form.target_value} onChange={upd('target_value')} disabled={form.target_type === 'NONE'} /></Field>
        <Field label="Boshlanish"><Input type="datetime-local" value={form.starts_at} onChange={upd('starts_at')} /></Field>
        <Field label="Tugash"><Input type="datetime-local" value={form.ends_at} onChange={upd('ends_at')} /></Field>
        <Field label="Auditoriya"><Select value={form.audience} onChange={upd('audience')}>{Object.entries(AD_AUDIENCE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Ustuvorlik"><Input type="number" value={form.priority} onChange={upd('priority')} /></Field>
        {form.audience.startsWith('SELECTED') && <div className="md:col-span-2"><Field label="Foydalanuvchi ID lari" hint="Vergul yoki bo'sh joy bilan ajrating"><Textarea value={form.selected_users} onChange={upd('selected_users')} /></Field></div>}
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Faol</label>
        {error && <div className="text-sm text-red-600 md:col-span-2">{error}</div>}
        <div className="flex justify-between md:col-span-2">
          {ad ? <Button type="button" variant="danger" onClick={() => confirm("Bannerni o'chirasizmi?") && remove.mutate()}>O'chirish</Button> : <span />}
          <Button type="submit" loading={save.isPending}>Saqlash</Button>
        </div>
      </form>
    </Modal>
  )
}

function Broadcasts() {
  const qc = useQueryClient()
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['broadcasts', page], queryFn: () => api.get<Paginated<Broadcast>>('/admin/broadcasts/', { page }), refetchInterval: 10000 })
  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'send' | 'cancel' }) => api.post(`/admin/broadcasts/${id}/${action}/`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['broadcasts'] }),
    onError: (e) => setError(errorMessage(e)),
  })
  return (
    <Card actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Xabar</Button>}>
      {error && <div className="mb-2 text-sm text-red-600">{error}</div>}
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        columns={[
          { key: 't', header: 'Sarlavha', render: (r) => <div className="font-medium">{r.title}<div className="max-w-xs truncate text-xs text-slate-500">{r.message}</div></div> },
          { key: 'a', header: 'Auditoriya', render: (r) => BC_AUDIENCE[r.audience] ?? r.audience },
          { key: 's', header: 'Holat', render: (r) => <Badge tone={BC_STATUS[r.status]?.[1] ?? 'slate'}>{BC_STATUS[r.status]?.[0] ?? r.status}</Badge> },
          { key: 'r', header: 'Qabul qiluvchi / yetkazildi / xato', render: (r) => `${r.recipient_count} / ${r.success_count} / ${r.failure_count}` },
          { key: 'd', header: 'Rejalashtirilgan', render: (r) => formatDateTime(r.scheduled_at) },
          { key: 'f', header: 'Tugagan', render: (r) => formatDateTime(r.finished_at) },
          {
            key: 'x', header: '', render: (r) => ['DRAFT', 'SCHEDULED'].includes(r.status) && (
              <div className="flex gap-1">
                {r.status === 'DRAFT' && <Button onClick={() => confirm('Xabar yuborilsinmi?') && act.mutate({ id: r.id, action: 'send' })}>Yuborish</Button>}
                <Button variant="ghost" onClick={() => act.mutate({ id: r.id, action: 'cancel' })}>Bekor</Button>
              </div>
            ),
          },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      <p className="mt-2 text-xs text-slate-500">"Yetkazildi" — Firebase xabarni qabul qilgani. Foydalanuvchi qurilmasida ko'rsatilganini Firebase kafolatlamaydi.</p>
      {creating && <BroadcastModal onClose={() => setCreating(false)} onDone={() => { setCreating(false); q.refetch() }} />}
    </Card>
  )
}

function BroadcastModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [form, setForm] = useState({ title: '', message: '', deep_link: '', audience: 'CUSTOMERS', selected_users: '', scheduled_at: '' })
  const [image, setImage] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const count = useQuery({ queryKey: ['audience-count', form.audience], queryFn: () => api.get<{ count: number | null }>('/admin/broadcasts/audience-count/', { audience: form.audience }) })
  const save = useMutation({
    mutationFn: async (sendNow: boolean) => {
      const b = await api.post<Broadcast>('/admin/broadcasts/', toFormData({
        ...form, scheduled_at: fromLocalInput(form.scheduled_at),
        selected_users: form.audience === 'SELECTED' ? parseIds(form.selected_users) : undefined, image: image ?? undefined,
      }))
      if (sendNow) await api.post(`/admin/broadcasts/${b.id}/send/`)
    },
    onSuccess: onDone,
    onError: (e) => setError(errorMessage(e)),
  })
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal open title="Yangi push xabar" onClose={onClose}>
      <div className="space-y-3">
        <Field label="Sarlavha"><Input required value={form.title} onChange={upd('title')} /></Field>
        <Field label="Matn"><Textarea required rows={3} value={form.message} onChange={upd('message')} /></Field>
        <Field label="Rasm (ixtiyoriy)"><Input type="file" accept="image/*" onChange={(e) => setImage(e.target.files?.[0] ?? null)} /></Field>
        <Field label="Deep link (ixtiyoriy)"><Input value={form.deep_link} onChange={upd('deep_link')} placeholder="volidam://products/…" /></Field>
        <Field label="Auditoriya" hint={count.data?.count != null ? `Taxminan ${count.data.count} ta foydalanuvchi` : undefined}>
          <Select value={form.audience} onChange={upd('audience')}>{Object.entries(BC_AUDIENCE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        </Field>
        {form.audience === 'SELECTED' && <Field label="Foydalanuvchi ID lari"><Textarea value={form.selected_users} onChange={upd('selected_users')} /></Field>}
        <Field label="Rejalashtirish (ixtiyoriy)"><Input type="datetime-local" value={form.scheduled_at} onChange={upd('scheduled_at')} /></Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" loading={save.isPending} onClick={() => save.mutate(false)} disabled={!form.title || !form.message}>Qoralama saqlash</Button>
          <Button loading={save.isPending} onClick={() => save.mutate(true)} disabled={!form.title || !form.message}>{form.scheduled_at ? 'Rejalashtirish' : 'Hozir yuborish'}</Button>
        </div>
      </div>
    </Modal>
  )
}
