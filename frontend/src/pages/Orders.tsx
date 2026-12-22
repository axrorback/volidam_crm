import { Link } from 'react-router-dom'

import { isFinal, useOrders } from '../api/queries'
import type { OrderSummary } from '../api/types'
import { Bottle } from '../components/Bottle'
import { LinkButton } from '../components/LinkButton'
import { Button, Empty, LoadError, Loading, Title } from '../components/ui'
import { dateTime, money } from '../lib/format'
import { STATUS_TEXT } from '../lib/orders'

function OrderCard({ order }: { order: OrderSummary }) {
  const active = !isFinal(order.status)
  return (
    <li>
      <Link to={`/orders/${order.id}`} className="block rounded-2xl bg-card p-4">
        <span className="flex items-center justify-between gap-3">
          <b className={`font-semibold ${active ? 'text-water' : order.status === 'DELIVERED' ? 'text-ok' : 'text-muted'}`}>{STATUS_TEXT[order.status]}</b>
          <b className="tabular-nums">{money(order.total_amount)}</b>
        </span>
        <span className="mt-1 flex justify-between gap-3 text-[15px] text-muted">
          <span>{order.order_number}, {order.item_count} ta mahsulot</span>
          <span className="shrink-0">{dateTime(order.created_at)}</span>
        </span>
      </Link>
    </li>
  )
}

export function Orders() {
  const { data, error, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } = useOrders()
  if (error && !data) return <LoadError error={error} onRetry={() => refetch()} />
  if (!data) return <Loading />
  const orders = data.pages.flatMap((page) => page.results)
  if (!orders.length) {
    return (
      <Empty picture={<Bottle volume={19} className="h-40" />} title="Hali buyurtma yo'q" text="Birinchi buyurtmangiz holatini shu yerda kuzatasiz.">
        <LinkButton to="/">Katalogni ochish</LinkButton>
      </Empty>
    )
  }
  return (
    <>
      <Title>Buyurtmalar</Title>
      <ul className="space-y-3">{orders.map((order) => <OrderCard key={order.id} order={order} />)}</ul>
      {hasNextPage && <Button variant="soft" className="mt-4" busy={isFetchingNextPage} onClick={() => fetchNextPage()}>Yana ko'rsatish</Button>}
    </>
  )
}
