const money = new Intl.NumberFormat('uz-UZ', { maximumFractionDigits: 0 })

export const formatMoney = (v: string | number | null | undefined, currency = "so'm") =>
  v === null || v === undefined || v === '' ? '—' : `${money.format(Number(v))} ${currency}`

export const formatDateTime = (v: string | null | undefined) =>
  v ? new Date(v).toLocaleString('uz-UZ', { dateStyle: 'short', timeStyle: 'short' }) : '—'

export const formatDate = (v: string | null | undefined) => (v ? new Date(v).toLocaleDateString('uz-UZ') : '—')

export const formatDuration = (seconds: number | null | undefined) => {
  if (seconds === null || seconds === undefined) return '—'
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return h ? `${h} soat ${m} daq` : `${m} daq`
}

export const ORDER_STATUS_LABELS: Record<string, string> = {
  PENDING_PAYMENT: "To'lov kutilmoqda",
  CONFIRMED: 'Tasdiqlangan',
  PREPARING: 'Tayyorlanmoqda',
  READY_FOR_DISPATCH: 'Kuryer kutilmoqda',
  ASSIGNED: 'Biriktirilgan',
  ACCEPTED: 'Kuryer qabul qildi',
  PICKED_UP: 'Olib chiqildi',
  ON_THE_WAY: "Yo'lda",
  DELIVERED: 'Yetkazildi',
  CANCELLED: 'Bekor qilingan',
  FAILED_DELIVERY: 'Yetkazilmadi',
  RETURNED: 'Qaytarildi',
}

export const PAYMENT_STATUS_LABELS: Record<string, string> = {
  UNPAID: "To'lanmagan",
  PENDING: 'Kutilmoqda',
  PAID: "To'langan",
  FAILED: 'Xato',
  CANCELLED: 'Bekor',
  REFUND_PENDING: 'Qaytarish kutilmoqda',
  REFUNDED: 'Qaytarilgan',
}

export function statusTone(status: string): 'green' | 'red' | 'amber' | 'blue' | 'slate' {
  if (['DELIVERED', 'PAID', 'VERIFIED', 'APPROVED', 'RESOLVED'].includes(status)) return 'green'
  if (['CANCELLED', 'FAILED_DELIVERY', 'FAILED', 'CRITICAL', 'REJECTED', 'RETURNED'].includes(status)) return 'red'
  if (['PENDING_PAYMENT', 'PENDING', 'WARNING', 'LOW_ACCURACY', 'REFUND_PENDING', 'OPEN', 'READY_FOR_DISPATCH'].includes(status)) return 'amber'
  if (['ACCEPTED', 'PICKED_UP', 'ON_THE_WAY', 'ASSIGNED', 'CONFIRMED', 'PREPARING'].includes(status)) return 'blue'
  return 'slate'
}
