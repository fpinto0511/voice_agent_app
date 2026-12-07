import { useEffect, useReducer, useRef } from 'react'
import { askStream } from '../api/askStream'
import { ApiError, userMessage } from '../api/errors'
import type { AskResponse } from '../api/types'
import { STAGE_LABELS, STARTING_UP } from '../labels'
import { entriesReducer, type Entry } from './entriesReducer'

const STARTING_UP_AFTER_MS = 4000
export const ASK_TIMEOUT_MS = 60_000

interface Options {
  onStart?: () => void // a question is about to run (stops the previous answer's audio)
  onAnswered?: (id: number, result: AskResponse) => void // right after the answer is dispatched (speech starts here)
}

/** The list of asked questions, and the way to ask one more. One question runs at a time (FR-FE-5). */
export function useAsk({ onStart, onAnswered }: Options = {}) {
  const [entries, dispatch] = useReducer(entriesReducer, [])
  const nextId = useRef(1)
  // A ref, not `entries`, so two submits in the same tick cannot both pass the check.
  const running = useRef<AbortController | null>(null)

  // Leaving the page cancels the request that is still in flight.
  useEffect(() => () => running.current?.abort(), [])

  async function run(id: number, question: string) {
    const controller = new AbortController()
    running.current = controller
    // If nothing has arrived after 4 s the backend is probably waking up (FR-FE-12).
    const startingUp = setTimeout(() => dispatch({ type: 'status', id, label: STARTING_UP }), STARTING_UP_AFTER_MS)
    // Overall limit. A timeout abort is a failure to show; an abort from leaving the page is not.
    let timedOut = false
    const timeout = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, ASK_TIMEOUT_MS)
    try {
      const { timings, ...result } = await askStream(
        question,
        (stage) => {
          clearTimeout(startingUp)
          // A stage this version does not know keeps the label it has.
          if (Object.hasOwn(STAGE_LABELS, stage)) dispatch({ type: 'status', id, label: STAGE_LABELS[stage] })
        },
        controller.signal,
      )
      dispatch({ type: 'answered', id, result, totalMs: timings.total_ms })
      onAnswered?.(id, result)
    } catch (error) {
      if (controller.signal.aborted && !timedOut) return
      const apiError = timedOut
        ? new ApiError('connection_lost', 'Timed out')
        : error instanceof ApiError
          ? error
          : new ApiError('unknown', '')
      dispatch({ type: 'failed', id, errorMessage: userMessage(apiError) })
    } finally {
      clearTimeout(startingUp)
      clearTimeout(timeout)
      if (running.current === controller) running.current = null
    }
  }

  /** `timing` is for voice: when recording stopped and how long the transcription took (FR-FE-27). */
  function submit(question: string, source: Entry['source'], timing: Pick<Entry, 'startedAt' | 'heardMs'> = {}) {
    if (running.current) return
    const id = nextId.current++
    onStart?.()
    dispatch({ type: 'start', id, question, source, ...timing, startedAt: timing.startedAt ?? performance.now() })
    void run(id, question)
  }

  function retry(id: number) {
    const entry = entries.find((e) => e.id === id)
    if (running.current || entry?.status !== 'failed') return
    onStart?.()
    dispatch({ type: 'retry', id, startedAt: performance.now() })
    void run(id, entry.question)
  }

  return {
    entries,
    busy: entries.some((e) => e.status === 'pending'),
    submit,
    retry,
    toggle: (id: number) => dispatch({ type: 'toggle', id }),
  }
}
