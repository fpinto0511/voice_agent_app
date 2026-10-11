// POST /api/ask as server-sent events (Contract B). fetch, not EventSource: EventSource cannot POST.
import { call } from './client'
import { ApiError } from './errors'
import { parseSse } from './sse'
import type { ProgressStage, ResultEvent } from './types'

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
          const { stage, step } = JSON.parse(data)
          onProgress(stage, step)
        } else if (event === 'result') {
          return JSON.parse(data)
        } else if (event === 'error') {
          const { code, message } = JSON.parse(data)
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
