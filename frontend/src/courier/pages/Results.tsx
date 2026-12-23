import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Button, Card, LoadError, Loading, Row, Title } from '../../components/ui'
import { dateTime, money } from '../../lib/format'
import { useHistory, useProfile, useStatistics } from '../queries'

const DAY = 86_400_000
const TASHKENT_OFFSET_MS = 5 * 60 * 60 * 1000
const PERIODS = [['Bugun', 0], ['7 kun', 6], ['Hammasi', null]] as const

const daysAgo = (days: number) => new Date(Date.now() + TASHKENT_OFFSET_MS - days * DAY).toISOString().slice(0, 10)

function Choice<T extends string>({ label, options, value, onChange }: { label: string; options: readonly (readonly [T, string])[]; value: T; onChange: (value: T) => void }) {
  return (
    <div role="group" aria-label={label} className="grid auto-cols-fr grid-flow-col gap-1 rounded-2xl bg-sunken p-1">
      {options.map(([key, text]) => (
        <button
          key={key}
          type="button"
          aria-pressed={key === value}
          onClick={() => onChange(key)}
          className={`min-h-11 rounded-xl font-semibold ${key === value ? 'bg-card shadow-sm' : 'text-muted'}`}
        >
          {text}
        </button>
      ))}
    </div>
  )
}

function Statistics() {
  const [days, setDays] = useState<number | null>(0)
  const { data, error, refetch } = useStatistics(days === null ? '' : daysAgo(days))
  const { data: profile } = useProfile()
  const minutes = profile?.average_delivery_seconds ? Math.round(profile.average_delivery_seconds / 60) : null
  return (
    <>
      <Choice label="Davr" options={PERIODS.map(([text, n]) => [String(n), text] as const)} value={String(days)} onChange={(key) => setDays(key === 'null' ? null : Number(key))} />
      {error && !data ? <LoadError error={error} onRetry={() => refetch()} /> : !data ? <Loading /> : (
        <Card>
          <p className="text-[40px] leading-none font-bold tabular-nums">{data.delivered}</p>
          <p className="mt-1 mb-3 text-muted">buyurtma yetkazildi</p>
          <Row label="Yig'ilgan naqd pul" value={<b>{money(data.cash_collected)}</b>} />
          <Row label="Yetkazilmadi" value={data.failed} />
          <Row label="Rad etilgan yoki o'tkazib yuborilgan taklif" value={data.offers_rejected + data.offers_expired} />
        </Card>
      )}
      <Card title="Umumiy">
        <Row label="Reyting" value={profile?.rating ? `${profile.rating} / 5` : "Hali yo'q"} />
        <Row label="O'rtacha yetkazish vaqti" value={minutes ? `${minutes} daqiqa` : "Hali yo'q"} />
      </Card>
    </>
  )
}

function History() {
  const [group, setGroup] = useState<'completed' | 'failed'>('completed')
  const { data, error, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } = useHistory(group)
  const orders = data?.pages.flatMap((page) => page.results)
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-bold">Tarix</h2>
      <Choice label="Buyurtmalar" options={[['completed', 'Yetkazilgan'], ['failed', 'Yetkazilmagan']] as const} value={group} onChange={setGroup} />
      {error && !orders ? <LoadError error={error} onRetry={() => refetch()} /> : !orders ? <Loading /> : (
        <>
          {!orders.length && <p className="py-6 text-center text-muted">Bu yerda hali buyurtma yo'q.</p>}
          {orders.map((order) => (
            <Link key={order.id} to={`/orders/${order.id}`} className="flex justify-between gap-3 rounded-2xl bg-card p-4 active:bg-sunken">
              <span className="min-w-0">
                <b>{order.order_number}</b>
                <span className="block truncate text-[15px] text-muted">{order.delivery_address.full_address}</span>
              </span>
              <span className="shrink-0 text-right">
                {money(order.settlement.collected ?? order.total_amount)}
                <time className="block text-[15px] text-muted">{dateTime(order.delivered_at ?? order.created_at)}</time>
              </span>
            </Link>
          ))}
          {hasNextPage && <Button variant="soft" busy={isFetchingNextPage} onClick={() => void fetchNextPage()}>Yana ko'rsatish</Button>}
        </>
      )}
    </section>
  )
}

export function Results() {
  return (
    <div className="space-y-4">
      <Title>Natijalar</Title>
      <Statistics />
      <History />
    </div>
  )
}
