// POST /api/ask as server-sent events (Contract B). fetch, not EventSource: EventSource cannot POST.
import { call } from './client'
import { ApiError } from './errors'
import { parseSse } from './sse'
import type { ProgressEvent, ProgressStage, ResultEvent } from './types'

const lost = (why: string) => new ApiError('connection_lost', why)

/** JSON.parse that throws connection_lost, so a garbled frame never shows a raw SyntaxError (FR-FE-52). */
function parseEvent(data: string): unknown {
  try {
    return JSON.parse(data)
  } catch {
    throw lost('Event was not JSON')
  }
}

/** The least ResultEvent needs for the UI to render without throwing; the chart type is checked later. */
function isResult(value: unknown): value is ResultEvent {
  const v = value as Record<string, unknown> | null
  const chart = v?.chart_spec as Record<string, unknown> | null | undefined
  return (
    typeof v === 'object' && v !== null &&
    typeof v.status === 'string' &&
    typeof v.answer === 'string' &&
    Array.isArray(v.rows) &&
    typeof chart === 'object' && chart !== null && typeof chart.type === 'string' &&
    typeof v.timings === 'object' && v.timings !== null
  )
}

/** Resolves with the `result` payload; rejects with an ApiError (also when the stream ends early). */
export async function askStream(
  question: string,
  onProgress: (stage: ProgressStage, step: number) => void,
  signal?: AbortSignal,
): Promise<ResultEvent> {
  // Pre-check failures (rate limit, long question) are ordinary HTTP errors and throw here.
  const response = await call('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ question }),
    signal,
  })
  if (!response.body) throw new ApiError('connection_lost', 'No response body')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) throw new ApiError('connection_lost', 'Stream ended without a result')
      const parsed = parseSse(buffer + decoder.decode(value, { stream: true }))
      buffer = parsed.rest
      for (const { event, data } of parsed.events) {
        if (event === 'progress') {
          const { stage, step } = parseEvent(data) as ProgressEvent
          onProgress(stage, step)
        } else if (event === 'result') {
          const payload = parseEvent(data)
          if (!isResult(payload)) throw lost('Malformed result')
          return payload
        } else if (event === 'error') {
          const { code, message } = parseEvent(data) as { code: string; message: string }
          throw new ApiError(code, message)
        }
        // Unknown events are ignored.
      }
    }
  } catch (error) {
    // A broken connection mid-stream; aborts and ApiErrors pass through unchanged.
    if (error instanceof TypeError) throw new ApiError('connection_lost', 'Network error')
    throw error
  } finally {
    void reader.cancel().catch(() => {}) // stop reading anything after the terminal event
  }
}
