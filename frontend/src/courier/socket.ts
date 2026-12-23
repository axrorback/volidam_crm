import { accessToken } from '../api/client'

export type SocketEvent = { type: string; payload: unknown }
type Handlers = { onEvent: (event: SocketEvent) => void; onOpen: (reconnected: boolean) => void; onLost: () => void }

const HEARTBEAT_MS = 20_000
const MAX_DELAY_MS = 30_000

/**
 * A WebSocket that keeps itself alive: reconnects with growing pauses, notices
 * a silently dead mobile connection, and reconnects at once when the app is
 * shown again. The token travels as a subprotocol, so it never appears in URLs.
 */
export function openSocket(path: string, { onEvent, onOpen, onLost }: Handlers) {
  let socket: WebSocket | null = null
  let stopped = false
  let connecting = false
  let opened = false // at least once
  let renewToken = false
  let attempt = 0
  let alive = true
  let retryTimer: ReturnType<typeof setTimeout> | undefined
  let heartbeat: ReturnType<typeof setInterval> | undefined

  const isOpen = () => socket?.readyState === WebSocket.OPEN
  const send = (message: object) => {
    if (!isOpen()) return false
    socket!.send(JSON.stringify(message))
    return true
  }

  function lost() {
    clearInterval(heartbeat)
    clearTimeout(retryTimer)
    const old = socket
    socket = null
    if (old) {
      old.onopen = old.onmessage = old.onclose = null
      old.close()
    }
    connecting = false
    if (stopped) return
    onLost()
    retryTimer = setTimeout(connect, Math.min(MAX_DELAY_MS, 1_000 * 2 ** attempt++))
  }

  function ping() {
    if (!alive) return lost()
    alive = false // the pong sets it back
    send({ type: 'ping' })
  }

  async function connect() {
    if (stopped || connecting || socket) return
    clearTimeout(retryTimer)
    connecting = true
    let token: string
    try {
      token = await accessToken(renewToken)
    } catch {
      return lost()
    }
    if (stopped) return
    renewToken = true // a refused handshake looks like any other failure, so get a fresh token next time
    const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
    socket = new WebSocket(`${scheme}://${window.location.host}${path}`, [`bearer.${token}`])
    socket.onclose = lost
    socket.onopen = () => {
      connecting = renewToken = false
      attempt = 0
      alive = true
      onOpen(opened)
      opened = true
      ping()
      heartbeat = setInterval(ping, HEARTBEAT_MS)
    }
    socket.onmessage = ({ data }) => {
      alive = true
      onEvent(JSON.parse(data as string) as SocketEvent)
    }
  }

  const wake = () => {
    if (document.hidden) return
    if (isOpen()) ping()
    else void connect()
  }
  document.addEventListener('visibilitychange', wake)
  window.addEventListener('online', wake)
  void connect()

  return {
    send,
    close() {
      stopped = true
      document.removeEventListener('visibilitychange', wake)
      window.removeEventListener('online', wake)
      lost()
    },
  }
}
