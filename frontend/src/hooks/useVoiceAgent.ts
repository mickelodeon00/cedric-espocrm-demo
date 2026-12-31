import { useCallback, useRef, useState } from 'react'

export type VoiceStatus = 'idle' | 'connecting' | 'live' | 'error'

export type TranscriptEntry = {
  id: string
  role: 'user' | 'assistant'
  text: string
}

const API_URL = import.meta.env.VITE_API_URL
const REALTIME_CALLS_URL = 'https://api.openai.com/v1/realtime/calls'
const MAX_SESSION_SECONDS = 300

type RealtimeEvent = {
  type: string
  transcript?: string
  call_id?: string
  name?: string
  arguments?: string
  error?: { message?: string }
}

export function useVoiceAgent() {
  const [status, setStatus] = useState<VoiceStatus>('idle')
  const [error, setError] = useState<string | null>(null)
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([])
  const [remainingSeconds, setRemainingSeconds] = useState<number>(MAX_SESSION_SECONDS)

  const pcRef = useRef<RTCPeerConnection | null>(null)
  const dcRef = useRef<RTCDataChannel | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const responseActiveRef = useRef(false)
  const pendingToolsRef = useRef(0)
  const wantsResponseRef = useRef(false)
  const timerRef = useRef<number | undefined>(undefined)

  const addEntry = useCallback(
    (role: TranscriptEntry['role'], text: string) => {
      const cleaned = text.trim()
      if (!cleaned) return
      setTranscript((prev) => [
        ...prev,
        { id: crypto.randomUUID(), role, text: cleaned },
      ])
    },
    [],
  )

  const sendEvent = useCallback((event: Record<string, unknown>) => {
    const dc = dcRef.current
    if (!dc || dc.readyState !== 'open') return
    dc.send(JSON.stringify(event))
  }, [])

  const requestResponse = useCallback(() => {
    if (responseActiveRef.current || pendingToolsRef.current > 0) {
      wantsResponseRef.current = true
      return
    }
    wantsResponseRef.current = false
    sendEvent({ type: 'response.create' })
  }, [sendEvent])

  const runTool = useCallback(
    async (callId: string, name: string, rawArgs: string) => {
      const args = rawArgs ? JSON.parse(rawArgs) : {}
      pendingToolsRef.current += 1

      let output: unknown
      try {
        const response = await fetch(`${API_URL}/api/tools/${name}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(args),
        })
        output = response.ok
          ? await response.json()
          : { error: `Tool HTTP ${response.status}: ${await response.text()}` }
      } catch (err) {
        output = {
          error: err instanceof Error ? err.message : 'Tool request failed',
        }
      } finally {
        pendingToolsRef.current = Math.max(0, pendingToolsRef.current - 1)
      }

      sendEvent({
        type: 'conversation.item.create',
        item: {
          type: 'function_call_output',
          call_id: callId,
          output: JSON.stringify(output),
        },
      })
      requestResponse()
    },
    [requestResponse, sendEvent],
  )

  const handleEvent = useCallback(
    (raw: string) => {
      const event: RealtimeEvent = JSON.parse(raw)

      if (event.type === 'response.created') {
        responseActiveRef.current = true
        return
      }

      if (event.type === 'response.done') {
        responseActiveRef.current = false
        if (wantsResponseRef.current) requestResponse()
        return
      }

      if (event.type === 'conversation.item.input_audio_transcription.completed') {
        if (event.transcript) addEntry('user', event.transcript)
        return
      }

      if (
        event.type === 'response.output_audio_transcript.done' ||
        event.type === 'response.audio_transcript.done'
      ) {
        if (event.transcript) addEntry('assistant', event.transcript)
        return
      }

      if (
        event.type === 'response.function_call_arguments.done' &&
        event.call_id &&
        event.name
      ) {
        void runTool(event.call_id, event.name, event.arguments ?? '{}')
        return
      }

      if (event.type === 'error' && event.error?.message) {
        setError(event.error.message)
      }
    },
    [addEntry, requestResponse, runTool],
  )

  const stop = useCallback(() => {
    window.clearInterval(timerRef.current)
    timerRef.current = undefined
    dcRef.current?.close()
    pcRef.current?.close()
    streamRef.current?.getTracks().forEach((track) => track.stop())
    if (audioRef.current) audioRef.current.srcObject = null

    dcRef.current = null
    pcRef.current = null
    streamRef.current = null
    responseActiveRef.current = false
    pendingToolsRef.current = 0
    wantsResponseRef.current = false
    setRemainingSeconds(MAX_SESSION_SECONDS)
    setStatus('idle')
  }, [])

  const start = useCallback(async () => {
    setError(null)
    setStatus('connecting')

    try {
      const secretRes = await fetch(`${API_URL}/api/session`, {
        method: 'POST',
      })
      if (!secretRes.ok) {
        throw new Error('Could not start voice session. Check backend logs.')
      }
      const secretData = (await secretRes.json()) as { value: string }

      const pc = new RTCPeerConnection()
      pcRef.current = pc

      const audio = new Audio()
      audio.autoplay = true
      audioRef.current = audio
      pc.ontrack = (event) => {
        audio.srcObject = event.streams[0]
      }

      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      stream.getTracks().forEach((track) => pc.addTrack(track, stream))

      const dc = pc.createDataChannel('oai-events')
      dcRef.current = dc
      dc.onopen = () => {
        setStatus('live')
        setRemainingSeconds(MAX_SESSION_SECONDS)
        window.clearInterval(timerRef.current)
        timerRef.current = window.setInterval(() => {
          setRemainingSeconds((prev) => {
            if (prev <= 1) {
              stop()
              setError('Session reached the 5-minute limit. Click Start Voice to continue.')
              return MAX_SESSION_SECONDS
            }
            return prev - 1
          })
        }, 1000)
        requestResponse()
      }
      dc.onmessage = (event) => handleEvent(event.data)
      dc.onclose = () => setStatus('idle')

      const offer = await pc.createOffer()
      await pc.setLocalDescription(offer)

      const sdpRes = await fetch(REALTIME_CALLS_URL, {
        method: 'POST',
        body: offer.sdp,
        headers: {
          Authorization: `Bearer ${secretData.value}`,
          'Content-Type': 'application/sdp',
        },
      })
      if (!sdpRes.ok) {
        throw new Error('Voice connection failed. Please try again.')
      }

      const answerSdp = await sdpRes.text()
      await pc.setRemoteDescription({ type: 'answer', sdp: answerSdp })
    } catch (err) {
      stop()
      setStatus('error')
      setError(err instanceof Error ? err.message : 'Could not start voice.')
    }
  }, [handleEvent, requestResponse, stop])

  const sendText = useCallback(
    (text: string) => {
      const cleaned = text.trim()
      if (!cleaned || status !== 'live') return
      addEntry('user', cleaned)
      sendEvent({
        type: 'conversation.item.create',
        item: {
          type: 'message',
          role: 'user',
          content: [{ type: 'input_text', text: cleaned }],
        },
      })
      requestResponse()
    },
    [addEntry, requestResponse, sendEvent, status],
  )

  return { status, error, transcript, remainingSeconds, start, stop, sendText }
}
