import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { Send } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Badge, Button, Empty, Input, Select, Spinner, StatCard, StatusBadge } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDateTime, formatMoney } from '../lib/format'
import { useSocket, type WsEvent } from '../lib/ws'
import type { ChatMessage, ConversationSummary } from '../types'

interface Detail {
  conversation: ConversationSummary
  messages: ChatMessage[]
  has_more: boolean
  context: {
    user: { id: string; full_name: string; phone: string; role: string; date_joined: string; is_active: boolean }
    recent_orders: { id: string; order_number: string; status: string; total_amount: string; payment_method: string; payment_status: string; created_at: string }[]
  }
}
interface Stats { open: number; assigned: number; mine: number; resolved: number; operators: { id: string; full_name: string; role: string }[] }

const STATUS_LABEL: Record<string, string> = { OPEN: 'Navbatda', ASSIGNED: 'Jarayonda', RESOLVED: 'Hal qilindi', CLOSED: 'Yopildi' }
const TOPIC_LABEL: Record<string, string> = { ORDER: 'Buyurtma', PAYMENT: "To'lov", DELIVERY: 'Yetkazish', ACCOUNT: 'Hisob', OTHER: 'Boshqa' }

/** Operator dashboard: live queue + chat + requester context. */
export default function SupportPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [scope, setScope] = useState<'all' | 'mine' | 'unassigned'>('all')
  const [status, setStatus] = useState('OPEN,ASSIGNED')
  const [search, setSearch] = useState('')
  const filters = { scope: scope === 'all' ? undefined : scope, status: status || undefined, q: search || undefined }
  const list = useQuery({ queryKey: ['support-list', filters], queryFn: () => api.get<ConversationSummary[]>('/support/operator/conversations/', filters) })
  const stats = useQuery({ queryKey: ['support-stats'], queryFn: () => api.get<Stats>('/support/operator/conversations/stats/') })

  const onQueueEvent = (e: WsEvent) => {
    if (e.type === 'support.conversation') {
      qc.invalidateQueries({ queryKey: ['support-list'] })
      qc.invalidateQueries({ queryKey: ['support-stats'] })
      const c = e.payload as ConversationSummary
      if (c.status === 'OPEN' && c.operator_unread === 1 && document.hidden && 'Notification' in window && Notification.permission === 'granted') {
        new Notification('Yangi murojaat', { body: `${c.requester.full_name}: ${c.last_message_preview}` })
      }
    }
  }
  const { connected } = useSocket('/ws/support/operator/', onQueueEvent, () => list.refetch())
  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') void Notification.requestPermission()
  }, [])

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-lg font-semibold">Qo'llab-quvvatlash — operator paneli</h1>
        <Badge tone={connected ? 'green' : 'red'}>{connected ? 'Jonli' : 'Ulanmoqda…'}</Badge>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Navbatda" value={stats.data?.open ?? '—'} tone={stats.data?.open ? 'amber' : undefined} />
        <StatCard label="Jarayonda" value={stats.data?.assigned ?? '—'} />
        <StatCard label="Menga biriktirilgan" value={stats.data?.mine ?? '—'} />
        <StatCard label="Hal qilingan" value={stats.data?.resolved ?? '—'} tone="green" />
      </div>
      <div className="grid min-h-[600px] flex-1 grid-cols-1 overflow-hidden rounded-lg border bg-white lg:grid-cols-[320px_1fr]">
        <div className="flex min-h-0 flex-col border-r">
          <div className="space-y-2 border-b p-3">
            <div className="flex gap-1">
              {(['all', 'unassigned', 'mine'] as const).map((s) => (
                <button key={s} onClick={() => setScope(s)} className={clsx('rounded px-2 py-1 text-xs font-medium', scope === s ? 'bg-sky-600 text-white' : 'bg-slate-100 text-slate-600')}>
                  {s === 'all' ? 'Hammasi' : s === 'mine' ? 'Meniki' : 'Biriktirilmagan'}
                </button>
              ))}
            </div>
            <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Holat">
              <option value="OPEN,ASSIGNED">Faol</option>
              <option value="OPEN">Navbatda</option>
              <option value="RESOLVED,CLOSED">Yopilgan</option>
              <option value="">Barchasi</option>
            </Select>
            <Input placeholder="Qidirish: ism, telefon, buyurtma" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <ul className="min-h-0 flex-1 overflow-y-auto">
            {list.isLoading && <Spinner />}
            {list.data?.map((c) => (
              <li key={c.id}>
                <button onClick={() => navigate(`/support/${c.id}`)} className={clsx('w-full border-b px-3 py-2 text-left text-sm hover:bg-slate-50', c.id === id && 'bg-sky-50')}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium">{c.requester.full_name || c.requester.phone}</span>
                    {c.operator_unread > 0 && <span className="rounded-full bg-red-600 px-1.5 text-[10px] font-semibold text-white">{c.operator_unread}</span>}
                  </div>
                  <div className="truncate text-xs text-slate-600">{c.subject}</div>
                  <div className="truncate text-xs text-slate-400">{c.last_message_preview}</div>
                  <div className="mt-1 flex items-center gap-1">
                    <Badge tone={c.status === 'OPEN' ? 'amber' : c.status === 'ASSIGNED' ? 'blue' : 'green'}>{STATUS_LABEL[c.status]}</Badge>
                    <Badge>{c.requester.role === 'COURIER' ? 'Kuryer' : 'Mijoz'}</Badge>
                    {c.assigned_operator && <span className="truncate text-[11px] text-slate-400">{c.assigned_operator.full_name}</span>}
                  </div>
                </button>
              </li>
            ))}
            {list.data && !list.data.length && <Empty>Murojaatlar yo'q</Empty>}
          </ul>
        </div>
        {id ? <ChatPanel key={id} id={id} operators={stats.data?.operators ?? []} /> : <Empty>Chap tomondan suhbatni tanlang</Empty>}
      </div>
    </div>
  )
}

function ChatPanel({ id, operators }: { id: string; operators: Stats['operators'] }) {
  const qc = useQueryClient()
  const me = useAuth((s) => s.user)
  const detail = useQuery({ queryKey: ['support', id], queryFn: () => api.get<Detail>(`/support/operator/conversations/${id}/`) })
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [text, setText] = useState('')
  const [typing, setTyping] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const typingTimer = useRef<ReturnType<typeof setTimeout>>(undefined)

  useEffect(() => {
    if (detail.data) setMessages(detail.data.messages)
  }, [detail.data])
  useEffect(() => bottom.current?.scrollIntoView({ behavior: 'smooth' }), [messages.length])

  const sendRef = useRef<(d: unknown) => boolean>(() => false)
  const addMessage = (m: ChatMessage) => setMessages((prev) => (prev.some((x) => x.id === m.id) ? prev : [...prev, m]))
  const { send, connected } = useSocket(
    `/ws/support/${id}/`,
    (e) => {
      if (e.type === 'support.message' || e.type === 'message.ack') {
        const m = e.payload as ChatMessage
        addMessage(m)
        if (m.sender_role === 'CUSTOMER' || m.sender_role === 'COURIER') sendRef.current({ type: 'read' })
      } else if (e.type === 'support.typing') {
        const p = e.payload as { user_id: string; name: string }
        if (p.user_id !== me?.id) {
          setTyping(p.name)
          clearTimeout(typingTimer.current)
          typingTimer.current = setTimeout(() => setTyping(null), 3000)
        }
      } else if (e.type === 'error') setError((e.payload as { message?: string }).message ?? 'Xatolik')
    },
    () => detail.refetch(),
  )
  useEffect(() => {
    sendRef.current = send
  })

  const post = useMutation({
    mutationFn: (body: string) => api.post<ChatMessage>(`/support/operator/conversations/${id}/messages/`, { body, client_id: crypto.randomUUID() }),
    onSuccess: addMessage,
    onError: (e) => setError(errorMessage(e)),
  })
  const assign = useMutation({
    mutationFn: (operatorId?: string) => api.post(`/support/operator/conversations/${id}/assign/`, operatorId ? { operator_id: operatorId } : {}),
    onSuccess: () => { detail.refetch(); qc.invalidateQueries({ queryKey: ['support-list'] }) },
    onError: (e) => setError(errorMessage(e)),
  })
  const setStatus = useMutation({
    mutationFn: (status: string) => api.post(`/support/operator/conversations/${id}/status/`, { status }),
    onSuccess: () => { detail.refetch(); qc.invalidateQueries({ queryKey: ['support-list'] }) },
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const body = text.trim()
    if (!body) return
    setError(null)
    // Prefer the socket (lower latency); fall back to REST when disconnected.
    if (!(connected && send({ type: 'message.send', body, client_id: crypto.randomUUID() }))) post.mutate(body)
    setText('')
  }

  const conv = detail.data?.conversation
  const ctx = detail.data?.context
  const canWrite = conv && conv.status !== 'CLOSED'
  const grouped = useMemo(() => messages, [messages])
  if (detail.isLoading || !conv) return <Spinner />

  return (
    <div className="grid min-h-0 grid-cols-1 xl:grid-cols-[1fr_280px]">
      <div className="flex min-h-0 flex-col">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2">
          <div>
            <div className="font-semibold">{conv.subject}</div>
            <div className="text-xs text-slate-500">{TOPIC_LABEL[conv.topic]} · {conv.order_number && <Link className="text-sky-700" to={`/orders/${conv.order_id}`}>{conv.order_number}</Link>}</div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {conv.assigned_operator?.id !== me?.id && conv.status !== 'CLOSED' && <Button variant="secondary" onClick={() => assign.mutate(undefined)}>O'zimga olish</Button>}
            <Select className="w-44" value="" onChange={(e) => e.target.value && assign.mutate(e.target.value)} aria-label="Boshqa operatorga">
              <option value="">Boshqa operatorga…</option>
              {operators.filter((o) => o.id !== conv.assigned_operator?.id).map((o) => <option key={o.id} value={o.id}>{o.full_name}</option>)}
            </Select>
            {conv.status !== 'RESOLVED' && <Button variant="secondary" onClick={() => setStatus.mutate('RESOLVED')}>Hal qilindi</Button>}
            {conv.status !== 'CLOSED' && <Button variant="ghost" onClick={() => setStatus.mutate('CLOSED')}>Yopish</Button>}
          </div>
        </div>
        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto bg-slate-50 p-4" style={{ maxHeight: 520 }}>
          {grouped.map((m) =>
            m.kind === 'SYSTEM' ? (
              <div key={m.id} className="text-center text-xs text-slate-400">{m.body} · {formatDateTime(m.created_at)}</div>
            ) : (
              <div key={m.id} className={clsx('flex', ['OPERATOR', 'ADMIN', 'SUPERADMIN'].includes(m.sender_role) ? 'justify-end' : 'justify-start')}>
                <div className={clsx('max-w-[75%] rounded-lg px-3 py-2 text-sm shadow-sm', ['OPERATOR', 'ADMIN', 'SUPERADMIN'].includes(m.sender_role) ? 'bg-sky-600 text-white' : 'bg-white')}>
                  <div className="text-[11px] opacity-70">{m.sender_name}</div>
                  {m.has_attachment && <AttachmentImage messageId={m.id} />}
                  <div className="whitespace-pre-wrap">{m.body}</div>
                  <div className="mt-0.5 text-right text-[10px] opacity-60">{formatDateTime(m.created_at)}</div>
                </div>
              </div>
            ),
          )}
          {typing && <div className="text-xs italic text-slate-400">{typing} yozmoqda…</div>}
          <div ref={bottom} />
        </div>
        {error && <div className="px-4 text-sm text-red-600">{error}</div>}
        {canWrite ? (
          <form onSubmit={submit} className="flex gap-2 border-t p-3">
            <Input
              value={text}
              onChange={(e) => { setText(e.target.value); send({ type: 'typing' }) }}
              placeholder="Javob yozing…"
              aria-label="Xabar"
            />
            <Button type="submit" aria-label="Yuborish"><Send className="h-4 w-4" /></Button>
          </form>
        ) : (
          <div className="border-t p-3 text-center text-sm text-slate-400">Suhbat yopilgan</div>
        )}
      </div>
      {ctx && (
        <aside className="space-y-3 border-l p-4 text-sm">
          <div>
            <div className="text-xs uppercase text-slate-500">{ctx.user.role === 'COURIER' ? 'Kuryer' : 'Mijoz'}</div>
            <div className="font-semibold">{ctx.user.full_name}</div>
            <a className="text-sky-700" href={`tel:${ctx.user.phone}`}>{ctx.user.phone}</a>
            <div className="text-xs text-slate-500">Ro'yxatdan: {formatDateTime(ctx.user.date_joined)}</div>
            {ctx.user.role === 'CUSTOMER' && <Link className="text-xs text-sky-700" to={`/customers/${ctx.user.id}`}>Profilni ochish →</Link>}
          </div>
          <div>
            <div className="mb-1 text-xs uppercase text-slate-500">So'nggi buyurtmalar</div>
            <ul className="space-y-2">
              {ctx.recent_orders.map((o) => (
                <li key={o.id} className="rounded border p-2">
                  <Link className="font-medium text-sky-700" to={`/orders/${o.id}`}>{o.order_number}</Link>
                  <div className="flex flex-wrap gap-1 pt-1"><StatusBadge status={o.status} /><StatusBadge status={o.payment_status} kind="payment" /></div>
                  <div className="text-xs text-slate-500">{formatMoney(o.total_amount)} · {formatDateTime(o.created_at)}</div>
                </li>
              ))}
              {!ctx.recent_orders.length && <li className="text-slate-400">Buyurtmalar yo'q</li>}
            </ul>
          </div>
        </aside>
      )}
    </div>
  )
}

function AttachmentImage({ messageId }: { messageId: number }) {
  const [src, setSrc] = useState<string | null>(null)
  useEffect(() => {
    let url: string | null = null
    api.blob(`/support/messages/${messageId}/attachment/`).then((b) => { url = URL.createObjectURL(b); setSrc(url) }).catch(() => undefined)
    return () => { if (url) URL.revokeObjectURL(url) }
  }, [messageId])
  return src ? <img src={src} alt="Ilova" className="mb-1 max-h-48 rounded" /> : null
}
