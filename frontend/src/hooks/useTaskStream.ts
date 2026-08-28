/**
 * useTaskStream.ts — React hook for SSE-driven live task execution
 *
 * Opens an EventSource to /tasks/{taskId}/stream and accumulates events.
 * Cleans up on unmount or when taskId changes.
 */

import { useEffect, useRef, useState } from 'react'
import { streamTask, type SSEEvent } from '../lib/api'

export type StreamStatus = 'idle' | 'connecting' | 'streaming' | 'awaiting_approval' | 'completed' | 'failed'

export interface UseTaskStreamResult {
  events: SSEEvent[]
  status: StreamStatus
  approvalPayload: SSEEvent | null
  responseText: string | null       // Set when chat_agent emits ai_response
  error: string | null
}

export function useTaskStream(taskId: string | null): UseTaskStreamResult {
  const [events, setEvents] = useState<SSEEvent[]>([])
  const [status, setStatus] = useState<StreamStatus>('idle')
  const [approvalPayload, setApprovalPayload] = useState<SSEEvent | null>(null)
  const [responseText, setResponseText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const esRef = useRef<EventSource | null>(null)

  useEffect(() => {
    if (!taskId) {
      setEvents([])
      setStatus('idle')
      setApprovalPayload(null)
      setResponseText(null)
      setError(null)
      return
    }

    esRef.current?.close()

    setEvents([])
    setStatus('connecting')
    setApprovalPayload(null)
    setResponseText(null)
    setError(null)

    const es = streamTask(taskId)
    esRef.current = es

    es.onopen = () => setStatus('streaming')

    es.onmessage = (e: MessageEvent<string>) => {
      try {
        const event = JSON.parse(e.data) as SSEEvent

        if (event.type === 'ping') return

        if (event.type === 'ai_response') {
          setResponseText(String(event.text ?? ''))
          setEvents((prev) => [...prev, event])
          return
        }

        if (event.type === 'done') {
          const nextStatus: StreamStatus =
            event.status === 'completed' ? 'completed'
            : event.status === 'failed' ? 'failed'
            : 'completed'
          setStatus(nextStatus)
          es.close()
          return
        }

        if (event.type === 'approval_required') {
          setStatus('awaiting_approval')
          setApprovalPayload(event)
        }

        setEvents((prev) => [...prev, event])
      } catch {
        // Ignore malformed frames
      }
    }

    es.onerror = () => {
      setStatus((prev) => (prev === 'streaming' || prev === 'connecting') ? 'failed' : prev)
      setError('Connection lost')
      es.close()
    }

    return () => { es.close() }
  }, [taskId])

  return { events, status, approvalPayload, responseText, error }
}
