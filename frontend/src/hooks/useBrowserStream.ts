import { useCallback, useEffect, useRef, useState } from 'react'

export type ConnectionStatus = 'connecting' | 'live' | 'disconnected'

export type AgentCursor = {
  x: number
  y: number
  visible: boolean
  clicking: boolean
}

export type BrowserInput =
  | { type: 'resize'; width: number; height: number }
  | { type: 'move'; x: number; y: number }
  | { type: 'click'; x: number; y: number }
  | { type: 'wheel'; x: number; y: number; deltaX: number; deltaY: number }
  | { type: 'key'; key: string }

const WS_URL = import.meta.env.VITE_WS_URL
const CURSOR_IDLE_MS = 4000
const HIDDEN_CURSOR: AgentCursor = { x: 0, y: 0, visible: false, clicking: false }

export function useBrowserStream() {
  const [frame, setFrame] = useState<string | null>(null)
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const [cursor, setCursor] = useState<AgentCursor>(HIDDEN_CURSOR)
  const socketRef = useRef<WebSocket | null>(null)
  const hideTimerRef = useRef<number | undefined>(undefined)

  const clearCursor = useCallback(() => {
    window.clearTimeout(hideTimerRef.current)
    setCursor((prev) => (prev.visible ? { ...prev, visible: false, clicking: false } : prev))
  }, [])

  useEffect(() => {
    const socket = new WebSocket(WS_URL)
    socketRef.current = socket

    socket.onopen = () => setStatus('live')
    socket.onmessage = (event) => {
      if (typeof event.data === 'string' && event.data.startsWith('{')) {
        const msg = JSON.parse(event.data) as {
          type?: string
          x?: number
          y?: number
          visible?: boolean
          clicking?: boolean
        }
        if (msg.type === 'cursor' && msg.x != null && msg.y != null) {
          setCursor({
            x: msg.x,
            y: msg.y,
            visible: Boolean(msg.visible),
            clicking: Boolean(msg.clicking),
          })
          window.clearTimeout(hideTimerRef.current)
          if (msg.visible) {
            hideTimerRef.current = window.setTimeout(() => {
              setCursor((prev) => ({ ...prev, visible: false, clicking: false }))
            }, CURSOR_IDLE_MS)
          }
        }
        return
      }
      setFrame(`data:image/jpeg;base64,${event.data}`)
    }
    socket.onclose = () => {
      setStatus('disconnected')
      setCursor(HIDDEN_CURSOR)
    }

    return () => {
      window.clearTimeout(hideTimerRef.current)
      socket.close()
      socketRef.current = null
    }
  }, [])

  const sendInput = useCallback((input: BrowserInput) => {
    const socket = socketRef.current
    if (!socket || socket.readyState !== WebSocket.OPEN) return
    socket.send(JSON.stringify(input))
  }, [])

  return { frame, status, cursor, clearCursor, sendInput }
}
