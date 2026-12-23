import { useMutation, useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Pagination, Select, Table } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDateTime } from '../lib/format'
import type { Paginated, StaffUser } from '../types'

const ROLE: Record<string, string> = { OPERATOR: 'Operator', ADMIN: 'Administrator', SUPERADMIN: 'Super administrator' }

export default function StaffPage() {
  const me = useAuth((s) => s.user)
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['staff', page], queryFn: () => api.get<Paginated<StaffUser>>('/admin/staff/', { page }) })
  const toggle = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) => api.post(`/admin/staff/${id}/${active ? 'activate' : 'deactivate'}/`),
    onSuccess: () => q.refetch(),
    onError: (e) => setError(errorMessage(e)),
  })
  const canManage = (u: StaffUser) => u.id !== me?.id && u.role !== 'SUPERADMIN' && (u.role !== 'ADMIN' || me?.role === 'SUPERADMIN')
  return (
    <div>
      <PageHeader title="Xodimlar" actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Xodim qo'shish</Button>} />
      <Card>
        {error && <div className="mb-2 text-sm text-red-600">{error}</div>}
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          columns={[
            { key: 'n', header: 'Ism', render: (r) => <div className="font-medium">{r.full_name}<div className="text-xs text-slate-500">{r.phone}</div></div> },
            { key: 'r', header: 'Rol', render: (r) => <Badge tone={r.role === 'OPERATOR' ? 'blue' : 'amber'}>{ROLE[r.role]}</Badge> },
            { key: 's', header: 'Holat', render: (r) => (r.is_active ? <Badge tone="green">Faol</Badge> : <Badge tone="red">O'chirilgan</Badge>) },
            { key: 'l', header: 'Oxirgi kirish', render: (r) => formatDateTime(r.last_login) },
            {
              key: 'x', header: '', render: (r) => canManage(r) && (r.is_active
                ? <Button variant="ghost" onClick={() => confirm("Xodim o'chirilsinmi? Sessiyalari yopiladi.") && toggle.mutate({ id: r.id, active: false })}>O'chirish</Button>
                : <Button variant="ghost" onClick={() => toggle.mutate({ id: r.id, active: true })}>Faollashtirish</Button>),
            },
          ]}
        />
        {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      </Card>
      {creating && <CreateModal superadmin={me?.role === 'SUPERADMIN'} onClose={() => setCreating(false)} onDone={() => { setCreating(false); q.refetch() }} />}
    </div>
  )
}

function CreateModal({ superadmin, onClose, onDone }: { superadmin: boolean; onClose: () => void; onDone: () => void }) {
  const [form, setForm] = useState({ full_name: '', phone: '+998', password: '', role: 'OPERATOR' })
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({ mutationFn: () => api.post('/admin/staff/', form), onSuccess: onDone, onError: (e) => setError(errorMessage(e)) })
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal open title="Yangi xodim" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); setError(null); save.mutate() }} className="space-y-3">
        <Field label="To'liq ism"><Input required value={form.full_name} onChange={upd('full_name')} /></Field>
        <Field label="Telefon"><Input required value={form.phone} onChange={upd('phone')} /></Field>
        <Field label="Parol" hint="Kamida 10 belgi. Xodimga xavfsiz kanal orqali bering."><Input required type="password" minLength={10} autoComplete="new-password" value={form.password} onChange={upd('password')} /></Field>
        <Field label="Rol">
          <Select value={form.role} onChange={upd('role')}>
            <option value="OPERATOR">Operator (qo'llab-quvvatlash, buyurtmalarni ko'rish)</option>
            {superadmin && <option value="ADMIN">Administrator</option>}
          </Select>
        </Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Bekor qilish</Button>
          <Button type="submit" loading={save.isPending}>Yaratish</Button>
        </div>
      </form>
    </Modal>
  )
}
