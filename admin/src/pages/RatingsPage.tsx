import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, ErrorBox, PageHeader, Pagination, Select, Table } from '../components/ui'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { Paginated, Rating } from '../types'

export default function RatingsPage() {
  const [page, setPage] = useState(1)
  const [stars, setStars] = useState('')
  const q = useQuery({
    queryKey: ['ratings', page, stars],
    queryFn: () => api.get<Paginated<Rating>>('/admin/ratings/', { page, stars: stars || undefined }),
  })
  return (
    <div>
      <PageHeader title="Baholar" />
      <Card>
        <div className="mb-3">
          <Select value={stars} onChange={(e) => { setStars(e.target.value); setPage(1) }} className="w-44" aria-label="Baho">
            <option value="">Barcha baholar</option>
            {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} yulduz</option>)}
          </Select>
        </div>
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          columns={[
            { key: 's', header: 'Baho', render: (r) => <span role="img" aria-label={`${r.stars} yulduz`} className="text-amber-600">{'★'.repeat(r.stars)}<span className="text-slate-300">{'★'.repeat(5 - r.stars)}</span></span> },
            { key: 'o', header: 'Buyurtma', render: (r) => <Link className="text-sky-700" to={`/orders/${r.order}`}>{r.order_number}</Link> },
            { key: 'c', header: 'Kuryer', render: (r) => <Link className="text-sky-700" to={`/couriers/${r.courier}`}>{r.courier_name}</Link> },
            { key: 'm', header: 'Mijoz', render: (r) => r.customer_name },
            { key: 't', header: 'Sharh', render: (r) => r.comment || '—' },
            { key: 'd', header: 'Vaqt', render: (r) => formatDateTime(r.created_at) },
          ]}
        />
        {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      </Card>
    </div>
  )
}
