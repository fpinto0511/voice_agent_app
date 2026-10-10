import { useEffect, useReducer, useRef } from 'react'
import { ask } from '../api/client'
import { ApiError, userMessage } from '../api/errors'
import { entriesReducer, type Entry } from './entriesReducer'

/** The list of asked questions, and the way to ask one more. One question runs at a time (FR-FE-5). */
export function useAsk() {
  const [entries, dispatch] = useReducer(entriesReducer, [])
  const nextId = useRef(1)
  // A ref, not `entries`, so two submits in the same tick cannot both pass the check.
  const running = useRef<AbortController | null>(null)

  // Leaving the page cancels the request that is still in flight.
  useEffect(() => () => running.current?.abort(), [])

  async function run(id: number, question: string) {
    const controller = new AbortController()
    running.current = controller
    try {
      const result = await ask(question, controller.signal)
      dispatch({ type: 'answered', id, result })
    } catch (error) {
      if (controller.signal.aborted) return
      const apiError = error instanceof ApiError ? error : new ApiError('unknown', '')
      dispatch({ type: 'failed', id, errorMessage: userMessage(apiError) })
    } finally {
      if (running.current === controller) running.current = null
    }
  }

  function submit(question: string, source: Entry['source']) {
    if (running.current) return
    const id = nextId.current++
    dispatch({ type: 'start', id, question, source })
    void run(id, question)
  }

  function retry(id: number) {
    const entry = entries.find((e) => e.id === id)
    if (running.current || entry?.status !== 'failed') return
    dispatch({ type: 'retry', id })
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
