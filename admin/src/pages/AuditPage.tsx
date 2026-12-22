import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Card, ErrorBox, Input, PageHeader, Pagination, Table } from '../components/ui'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { AuditEntry, Paginated } from '../types'

export default function AuditPage() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState<number | null>(null)
  const q = useQuery({ queryKey: ['audit', page, search], queryFn: () => api.get<Paginated<AuditEntry>>('/admin/audit-logs/', { page, search: search || undefined }) })
  return (
    <div>
      <PageHeader title="Audit jurnali" />
      <Card>
        <Input placeholder="Amal yoki obyekt ID (masalan: courier.authorized)" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} className="mb-3 w-96" />
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          onRowClick={(r) => setOpen(open === r.id ? null : r.id)}
          columns={[
            { key: 'd', header: 'Vaqt', render: (r) => formatDateTime(r.created_at) },
            { key: 'a', header: 'Kim', render: (r) => <div>{r.actor_name ?? 'Tizim'}<div className="text-xs text-slate-500">{r.actor_role}</div></div> },
            { key: 'c', header: 'Amal', render: (r) => <code className="text-xs">{r.action}</code> },
            { key: 't', header: 'Obyekt', render: (r) => <span className="text-xs">{r.target_type} · {r.target_id}</span> },
            { key: 'i', header: 'IP', render: (r) => r.ip_address ?? '—' },
            { key: 'm', header: "Ma'lumot", render: (r) => (open === r.id ? <pre className="max-w-md whitespace-pre-wrap text-[11px]">{JSON.stringify(r.metadata, null, 1)}</pre> : <span className="text-xs text-slate-400">ko'rish uchun bosing</span>) },
          ]}
        />
        {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      </Card>
    </div>
  )
}
