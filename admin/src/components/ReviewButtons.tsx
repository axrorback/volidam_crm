import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { api, errorMessage } from '../lib/api'
import { Button, Textarea } from './ui'

export function ReviewButtons({ proofId, onDone }: { proofId: string; onDone: () => void }) {
  const [comment, setComment] = useState('')
  const [error, setError] = useState<string | null>(null)
  const review = useMutation({
    mutationFn: (approve: boolean) => api.post(`/admin/delivery-proofs/${proofId}/review/`, { approve, comment }),
    onSuccess: onDone,
    onError: (e) => setError(errorMessage(e)),
  })
  return (
    <div className="space-y-2 pt-2">
      <Textarea placeholder="Izoh (masalan: mijoz telefon orqali tasdiqladi)" value={comment} onChange={(e) => setComment(e.target.value)} rows={2} />
      {error && <div className="text-xs text-red-600">{error}</div>}
      <div className="flex gap-2">
        <Button onClick={() => review.mutate(true)} loading={review.isPending}>Tasdiqlash</Button>
        <Button variant="danger" onClick={() => review.mutate(false)} loading={review.isPending}>Rad etish</Button>
      </div>
    </div>
  )
}
