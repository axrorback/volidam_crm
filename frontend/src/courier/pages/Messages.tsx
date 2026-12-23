import { useEffect } from 'react'
import { Link } from 'react-router-dom'

import { Button, Empty, LoadError, Loading, Title } from '../../components/ui'
import { dateTime } from '../../lib/format'
import { useNotifications, useReadAll, useUnread } from '../queries'
import type { Notification } from '../types'

/** Other kinds are about orders this courier no longer has. */
const OPENS_ORDER = ['courier.assigned', 'courier.proof_approved', 'courier.proof_rejected']

function Message({ message }: { message: Notification }) {
  const body = (
    <>
      <span className="flex items-baseline justify-between gap-3">
        <b>{!message.is_read && <span className="mr-2 inline-block size-2 rounded-full bg-water align-middle"><span className="sr-only">Yangi. </span></span>}{message.title}</b>
        <time className="shrink-0 text-sm text-muted">{dateTime(message.created_at)}</time>
      </span>
      <span className="mt-1 block text-[15px] leading-snug">{message.body}</span>
    </>
  )
  const className = 'block rounded-2xl bg-card p-4'
  return OPENS_ORDER.includes(message.type) && message.data.order_id
    ? <Link to={`/orders/${message.data.order_id}`} className={`${className} active:bg-sunken`}>{body}</Link>
    : <div className={className}>{body}</div>
}

export function Messages() {
  const { data, error, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } = useNotifications()
  const { data: unread } = useUnread()
  const { mutate: readAll } = useReadAll()
  const loaded = Boolean(data)
  useEffect(() => {
    // The dots stay until the page is opened again, so the new ones can be told apart.
    if (loaded && unread) readAll()
  }, [loaded, unread, readAll])

  if (error && !data) return <LoadError error={error} onRetry={() => refetch()} />
  if (!data) return <Loading />
  const messages = data.pages.flatMap((page) => page.results)
  if (!messages.length) return <Empty title="Xabar yo'q" text="Buyurtmalar bo'yicha xabarlar shu yerda va botda chiqadi." />
  return (
    <div className="space-y-3">
      <Title>Xabarlar</Title>
      {messages.map((message) => <Message key={message.id} message={message} />)}
      {hasNextPage && <Button variant="soft" busy={isFetchingNextPage} onClick={() => void fetchNextPage()}>Yana ko'rsatish</Button>}
    </div>
  )
}
