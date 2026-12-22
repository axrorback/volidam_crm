import { useEffect, useRef, useState } from 'react'
import { refreshAccessToken } from './api'
import { useAuth } from './auth'

export interface WsEvent<T = unknown> { type: string; payload: T }

function wsBase(): string {
  const configured = import.meta.env.VITE_WS_URL as string | undefined
  if (configured) return configured
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${window.location.host}`
}

/**
 * Authenticated WebSocket with automatic reconnect (exponential backoff),
 * heartbeat pings and token refresh on auth failures. REST stays the source
 * of truth: pass `onReconnect` to refetch state after a reconnect.
 */
export function useSocket(path: string | null, onEvent: (e: WsEvent) => void, onReconnect?: () => void) {
  const [connected, setConnected] = useState(false)
  const socketRef = useRef<WebSocket | null>(null)
  const handler = useRef(onEvent)
  const reconnectHandler = useRef(onReconnect)
  useEffect(() => {
    handler.current = onEvent
    reconnectHandler.current = onReconnect
  })

  useEffect(() => {
    if (!path) return
    let stopped = false
    let attempt = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    let heartbeat: ReturnType<typeof setInterval> | undefined

    const connect = () => {
      const token = useAuth.getState().accessToken
      if (!token) return
      const ws = new WebSocket(`${wsBase()}${path}?token=${encodeURIComponent(token)}`)
      socketRef.current = ws
      ws.onopen = () => {
        if (attempt > 0) reconnectHandler.current?.()
        attempt = 0
        setConnected(true)
        heartbeat = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ type: 'ping' })), 25000)
      }
      ws.onmessage = (msg) => {
        try {
          const data = JSON.parse(msg.data) as WsEvent
          if (data.type !== 'pong') handler.current(data)
        } catch {
          /* ignore malformed frames */
        }
      }
      ws.onclose = async (ev) => {
        setConnected(false)
        clearInterval(heartbeat)
        if (stopped) return
        if (ev.code === 4401) {
          try {
            await refreshAccessToken()
          } catch {
            return
          }
        }
        if (ev.code === 4403) return
        attempt += 1
        timer = setTimeout(connect, Math.min(30000, 1000 * 2 ** attempt))
      }
    }
    connect()
    return () => {
      stopped = true
      clearTimeout(timer)
      clearInterval(heartbeat)
      socketRef.current?.close()
    }
  }, [path])

  const send = (data: unknown) => {
    const ws = socketRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(data))
      return true
    }
    return false
  }
  return { connected, send }
}
