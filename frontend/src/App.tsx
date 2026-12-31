import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, MouseEvent, WheelEvent } from 'react'
// import type { FormEvent } from 'react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
// import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import {
  useBrowserStream,
  type ConnectionStatus,
} from '@/hooks/useBrowserStream'
import { useVoiceAgent, type VoiceStatus } from '@/hooks/useVoiceAgent'
import { cn } from '@/lib/utils'

const BROWSER_STATUS_LABEL: Record<ConnectionStatus, string> = {
  connecting: 'Connecting',
  live: 'Live',
  disconnected: 'Disconnected',
}

const VOICE_STATUS_LABEL: Record<VoiceStatus, string> = {
  idle: 'Idle',
  connecting: 'Connecting',
  live: 'Listening',
  error: 'Error',
}

const RESIZE_DEBOUNCE_MS = 150
const MOVE_THROTTLE_MS = 40

function getCoords(event: MouseEvent<HTMLImageElement>) {
  const rect = event.currentTarget.getBoundingClientRect()
  return {
    x: event.clientX - rect.left,
    y: event.clientY - rect.top,
  }
}

export default function App() {
  const {
    frame,
    status: browserStatus,
    cursor,
    clearCursor,
    sendInput,
  } = useBrowserStream()
  const {
    status: voiceStatus,
    error: voiceError,
    transcript,
    remainingSeconds,
    start: startVoice,
    stop: stopVoice,
    // sendText,
  } = useVoiceAgent()

  const [hasStarted, setHasStarted] = useState(false)
  const [panelOpen, setPanelOpen] = useState(true)
  // const [draft, setDraft] = useState('')
  const viewportRef = useRef<HTMLDivElement | null>(null)
  const transcriptEndRef = useRef<HTMLDivElement | null>(null)
  const lastMoveRef = useRef(0)

  useEffect(() => {
    if (browserStatus !== 'live') return
    const container = viewportRef.current
    if (!container) return

    let timer: number | undefined
    const sendSize = () => {
      const { width, height } = container.getBoundingClientRect()
      if (width === 0 || height === 0) return
      sendInput({
        type: 'resize',
        width: Math.round(width),
        height: Math.round(height),
      })
    }

    sendSize()
    const observer = new ResizeObserver(() => {
      window.clearTimeout(timer)
      timer = window.setTimeout(sendSize, RESIZE_DEBOUNCE_MS)
    })
    observer.observe(container)

    return () => {
      window.clearTimeout(timer)
      observer.disconnect()
    }
  }, [browserStatus, panelOpen, sendInput])

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [transcript])

  function handleStartDemo() {
    setHasStarted(true)
    setPanelOpen(true)
    void startVoice()
  }

  function handleStopVoice() {
    stopVoice()
    clearCursor()
  }

  function handleMouseMove(event: MouseEvent<HTMLImageElement>) {
    const now = performance.now()
    if (now - lastMoveRef.current < MOVE_THROTTLE_MS) return
    lastMoveRef.current = now
    sendInput({ type: 'move', ...getCoords(event) })
  }

  function handleClick(event: MouseEvent<HTMLImageElement>) {
    clearCursor()
    event.currentTarget.focus()
    sendInput({ type: 'click', ...getCoords(event) })
  }

  function handleWheel(event: WheelEvent<HTMLImageElement>) {
    sendInput({
      type: 'wheel',
      ...getCoords(event),
      deltaX: event.deltaX,
      deltaY: event.deltaY,
    })
  }

  function handleKeyDown(event: KeyboardEvent<HTMLImageElement>) {
    if (['Shift', 'Control', 'Alt', 'Meta'].includes(event.key)) return
    event.preventDefault()
    sendInput({ type: 'key', key: event.key })
  }

  // function handleSubmit(event: FormEvent<HTMLFormElement>) {
  //   event.preventDefault()
  //   sendText(draft)
  //   setDraft('')
  // }

  const isVoiceActive = voiceStatus === 'live' || voiceStatus === 'connecting'

  return (
    <div className="relative flex h-screen w-screen overflow-hidden bg-background text-foreground">
      <main className="flex flex-1 flex-col min-w-0">
        <header className="flex h-12 shrink-0 items-center justify-between px-4 border-b border-border bg-background">
          <div className="flex items-center gap-2.5">
            <span className="text-sm font-semibold tracking-tight">
              Cedric for EspoCRM
            </span>
            <Badge
              variant={browserStatus === 'live' ? 'default' : 'secondary'}
              className="gap-1.5"
            >
              <span
                className={cn(
                  'h-1.5 w-1.5 rounded-full',
                  browserStatus === 'live' ? 'bg-emerald-400' : 'bg-muted-foreground',
                )}
              />
              {BROWSER_STATUS_LABEL[browserStatus]}
            </Badge>
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={() => setPanelOpen((open) => !open)}
          >
            {panelOpen ? 'Hide Agent' : 'Show Agent'}
          </Button>
        </header>

        <div
          ref={viewportRef}
          className="relative flex flex-1 items-center justify-center overflow-hidden bg-muted/30"
        >
          {frame ? (
            <img
              src={frame}
              alt="Live EspoCRM browser view"
              tabIndex={0}
              draggable={false}
              onMouseMove={handleMouseMove}
              onClick={handleClick}
              onWheel={handleWheel}
              onKeyDown={handleKeyDown}
              className="h-full w-full cursor-pointer object-contain outline-hidden"
            />
          ) : (
            <div className="flex flex-col items-center gap-2 text-center">
              <p className="text-sm font-medium text-foreground">
                Connecting to EspoCRM...
              </p>
              <p className="text-xs text-muted-foreground">
                Make sure the backend server is running and online.
              </p>
            </div>
          )}

          {cursor.visible && (
            <div
              className="pointer-events-none absolute top-0 left-0 z-20 transition-transform duration-200 ease-out"
              style={{ transform: `translate(${cursor.x}px, ${cursor.y}px)` }}
            >
              {cursor.clicking && (
                <span className="absolute -top-2 -left-2 h-5 w-5 rounded-full bg-zinc-900/25 animate-ping" />
              )}
              <div className="flex items-start gap-1">
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  className="drop-shadow-sm"
                >
                  <path
                    d="M4 3L20 11L12.5 13.5L10 21L4 3Z"
                    fill="#18181b"
                    stroke="#ffffff"
                    strokeWidth="2"
                    strokeLinejoin="round"
                  />
                </svg>
                <span className="mt-3 rounded-full bg-zinc-900 px-2 py-0.5 text-[10px] font-medium text-white shadow-sm">
                  Cedric
                </span>
              </div>
            </div>
          )}
        </div>
      </main>

      {panelOpen && (
        <aside className="flex w-80 shrink-0 flex-col border-l border-border bg-background">
          <header className="flex h-12 shrink-0 items-center justify-between px-4">
            <span className="text-sm font-semibold tracking-tight">
              Voice Agent
            </span>
            <div className="flex items-center gap-2">
              {voiceStatus === 'live' && (
                <span className="text-xs font-mono text-muted-foreground tabular-nums">
                  {Math.floor(remainingSeconds / 60)}:
                  {String(remainingSeconds % 60).padStart(2, '0')}
                </span>
              )}
              <Badge
                variant={
                  voiceStatus === 'live'
                    ? 'default'
                    : voiceStatus === 'error'
                      ? 'destructive'
                      : 'secondary'
                }
              >
                {VOICE_STATUS_LABEL[voiceStatus]}
              </Badge>
            </div>
          </header>
          <Separator />

          <ScrollArea className="flex-1 min-h-0 px-4 py-3">
            {transcript.length === 0 ? (
              <p className="text-sm leading-relaxed text-muted-foreground">
                Start voice and ask Cedric to explore EspoCRM or schedule a
                meeting live on screen.
              </p>
            ) : (
              <div className="flex flex-col gap-2.5">
                {transcript.map((entry) => (
                  <div
                    key={entry.id}
                    className={cn(
                      'max-w-[90%] rounded-xl px-3.5 py-2 text-sm leading-relaxed shadow-xs',
                      entry.role === 'user'
                        ? 'self-end bg-primary text-primary-foreground'
                        : 'self-start bg-muted text-foreground',
                    )}
                  >
                    {entry.text}
                  </div>
                ))}
                <div ref={transcriptEndRef} />
              </div>
            )}
          </ScrollArea>

          {voiceError && (
            <div className="mx-3 mb-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {voiceError}
            </div>
          )}

          <Separator />
          <div className="flex flex-col gap-2 p-3">
            <Button
              onClick={isVoiceActive ? handleStopVoice : startVoice}
              variant={isVoiceActive ? 'destructive' : 'default'}
              className="w-full"
            >
              {isVoiceActive ? 'End Voice' : 'Start Voice'}
            </Button>
            <p className="text-center text-[11px] text-muted-foreground">
              Sessions auto-end after 5 minutes.
            </p>
            {/*
            <form onSubmit={handleSubmit} className="flex gap-2">
              <Input
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                placeholder="Or type a message..."
                disabled={voiceStatus !== 'live'}
              />
              <Button
                type="submit"
                variant="secondary"
                disabled={voiceStatus !== 'live' || !draft.trim()}
              >
                Send
              </Button>
            </form>
            */}
          </div>
        </aside>
      )}

      {!hasStarted && (
        <div className="absolute inset-0 z-50 flex items-center justify-center bg-background/80 backdrop-blur-sm">
          <div className="flex w-full max-w-md flex-col gap-4 rounded-2xl border border-border bg-card p-8 text-center shadow-xl">
            <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-primary text-sm font-semibold text-primary-foreground">
              C
            </div>
            <div className="space-y-1.5">
              <h1 className="text-xl font-semibold tracking-tight">
                Cedric for EspoCRM
              </h1>
              <p className="text-sm leading-relaxed text-muted-foreground">
                Talk to an AI voice agent that navigates EspoCRM and schedules
                meetings live on screen. You can interrupt or change details
                anytime.
              </p>
            </div>
            <Button
              size="lg"
              className="w-full"
              onClick={handleStartDemo}
              disabled={browserStatus !== 'live'}
            >
              {browserStatus === 'live' ? 'Start Demo' : 'Connecting to CRM...'}
            </Button>
            <p className="text-xs text-muted-foreground">
              Microphone access is required. Sessions are capped at 5 minutes.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
