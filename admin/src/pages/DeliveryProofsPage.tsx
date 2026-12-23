import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ProofMap } from '../components/ProofMap'
import { ProofPhoto } from '../components/ProofPhoto'
import { ReviewButtons } from '../components/ReviewButtons'
import { Badge, Card, ErrorBox, Modal, PageHeader, Pagination, Select, Table } from '../components/ui'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { DeliveryProof, Paginated } from '../types'

const RESULT_LABELS: Record<DeliveryProof['result'], [string, 'green' | 'amber' | 'red' | 'slate']> = {
  NOT_CHECKED: ['Tekshirilmagan', 'slate'],
  VERIFIED: ['Tasdiqlangan', 'green'],
  WARNING: ['Ogohlantirish', 'amber'],
  LOW_ACCURACY: ['GPS aniqligi past', 'amber'],
  CRITICAL: ['Kritik', 'red'],
}
const REVIEW_LABELS: Record<DeliveryProof['review_status'], string> = { NOT_REQUIRED: 'Kerak emas', PENDING: 'Tekshiruv kutilmoqda', APPROVED: 'Tasdiqlandi', REJECTED: 'Rad etildi' }

export default function DeliveryProofsPage() {
  const [page, setPage] = useState(1)
  const [result, setResult] = useState('')
  const [review, setReview] = useState('')
  const [selected, setSelected] = useState<DeliveryProof | null>(null)
  const q = useQuery({
    queryKey: ['proofs', page, result, review],
    queryFn: () => api.get<Paginated<DeliveryProof>>('/admin/delivery-proofs/', { page, result: result || undefined, review_status: review || undefined }),
  })
  return (
    <div>
      <PageHeader title="Yetkazish isboti" />
      <Card>
        <div className="mb-3 flex gap-2">
          <Select value={review} onChange={(e) => { setReview(e.target.value); setPage(1) }} className="w-56" aria-label="Tekshiruv">
            <option value="">Barcha tekshiruvlar</option>
            {Object.entries(REVIEW_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Select value={result} onChange={(e) => { setResult(e.target.value); setPage(1) }} className="w-48" aria-label="Natija">
            <option value="">Barcha natijalar</option>
            {Object.entries(RESULT_LABELS).map(([k, [v]]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </div>
        <ErrorBox error={q.error} />
        <Table
          loading={q.isLoading}
          rows={q.data?.results}
          rowKey={(r) => r.id}
          onRowClick={setSelected}
          columns={[
            { key: 'o', header: 'Buyurtma', render: (r) => r.order_number },
            { key: 'c', header: 'Kuryer', render: (r) => r.courier_name },
            { key: 'd', header: 'Masofa', render: (r) => (r.distance_m != null ? `${Math.round(r.distance_m)} m` : '—'), className: 'text-right' },
            { key: 'a', header: 'GPS aniqligi', render: (r) => (r.gps_accuracy != null ? `±${Math.round(r.gps_accuracy)} m` : '—'), className: 'text-right' },
            { key: 'r', header: 'Natija', render: (r) => <Badge tone={RESULT_LABELS[r.result][1]}>{RESULT_LABELS[r.result][0]}</Badge> },
            { key: 'v', header: 'Tekshiruv', render: (r) => REVIEW_LABELS[r.review_status] },
            { key: 'n', header: 'Kuryer izohi', render: (r) => r.courier_note || '—' },
            { key: 't', header: 'Vaqt', render: (r) => formatDateTime(r.captured_at) },
          ]}
        />
        {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      </Card>
      {selected && (
        <Modal open wide title={`Isbot — ${selected.order_number}`} onClose={() => setSelected(null)}>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <ProofPhoto url={selected.photo_url} />
            <ProofMap proof={selected} />
          </div>
          <div className="mt-3 space-y-1 text-sm">
            <div>{selected.distance_m != null && <>Masofa: <b>{Math.round(selected.distance_m)} m</b> · GPS: ±{selected.gps_accuracy ?? '?'} m · </>}<Badge tone={RESULT_LABELS[selected.result][1]}>{RESULT_LABELS[selected.result][0]}</Badge></div>
            <div>Olingan: {formatDateTime(selected.captured_at)} · Serverga kelgan: {formatDateTime(selected.server_received_at)}</div>
            {selected.courier_note && <div>Kuryer izohi: {selected.courier_note}</div>}
            {selected.review_comment && <div>Tekshiruv izohi: {selected.review_comment}</div>}
            <Link className="text-sky-700" to={`/orders/${selected.order}`}>Buyurtmani ochish →</Link>
          </div>
          {selected.review_status === 'PENDING' && <ReviewButtons proofId={selected.id} onDone={() => { setSelected(null); q.refetch() }} />}
        </Modal>
      )}
    </div>
  )
}
