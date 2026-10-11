// useAsk against a fake streaming fetch: stage labels, the 4 s "Starting up" text, errors in the stream.
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fixtures } from '../fixtures'
import { STAGE_LABELS, STARTING_UP } from '../labels'
import { useAsk } from './useAsk'

vi.mock('../config', () => ({ API_URL: 'http://api.test' }))

const fetchMock = vi.fn()
beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  fetchMock.mockReset()
})

const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
const progress = (stage: string) => sse('progress', { stage, step: 1 })
const resultFrame = sse('result', { ...fixtures.bar, timings: { llm_ms: 900, sql_ms: 40, total_ms: 1200 } })

/** A 200 stream the test feeds by hand. */
function openStream() {
  const encoder = new TextEncoder()
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) })
  fetchMock.mockResolvedValue(new Response(body))
  return {
    send: (text: string) => act(async () => controller.enqueue(encoder.encode(text))),
    close: () => act(async () => controller.close()),
  }
}

const advance = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

function startQuestion() {
  const hook = renderHook(() => useAsk())
  act(() => hook.result.current.submit('Who scored most?', 'text'))
  return hook
}

describe('useAsk with an SSE stream', () => {
  it('sends Accept: text/event-stream and the question as JSON', () => {
    openStream()
    startQuestion()
    const [, init] = fetchMock.mock.calls[0]
    expect(init.headers.Accept).toBe('text/event-stream')
    expect(init.body).toBe(JSON.stringify({ question: 'Who scored most?' }))
  })

  it.each(Object.entries(STAGE_LABELS))('stage %s shows its label', async (stage, label) => {
    const stream = openStream()
    const { result } = startQuestion()
    await stream.send(progress(stage))
    expect(result.current.entries[0].statusLabel).toBe(label)
  })

  it('an unknown stage keeps the previous label', async () => {
    const stream = openStream()
    const { result } = startQuestion()
    await stream.send(progress('thinking'))
    await stream.send(progress('teleporting'))
    expect(result.current.entries[0].statusLabel).toBe(STAGE_LABELS.thinking)
  })

  it('a result event gives an answered entry and stores the total time', async () => {
    const stream = openStream()
    const { result } = startQuestion()
    await stream.send(progress('thinking') + resultFrame)
    expect(result.current.entries[0]).toMatchObject({ status: 'answered', totalMs: 1200, statusLabel: undefined })
    expect(result.current.entries[0].result).toEqual(fixtures.bar)
    expect(result.current.busy).toBe(false)
  })

  it('an error event fails the entry with the same text as an HTTP 502 before the stream', async () => {
    const stream = openStream()
    const streamed = startQuestion()
    await stream.send(sse('error', { code: 'llm_unavailable', message: 'raw' }))
    const fromStream = streamed.result.current.entries[0]

    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ error: { code: 'llm_unavailable', message: 'raw' } }), { status: 502 }),
    )
    const http = startQuestion()
    await advance(0)

    expect(fromStream.status).toBe('failed')
    expect(fromStream.errorMessage).toBe('The analyst is unavailable right now. Try again.')
    expect(http.result.current.entries[0].errorMessage).toBe(fromStream.errorMessage)
  })

  it('a stream that closes with no terminal event fails with Connection lost and makes one request', async () => {
    const stream = openStream()
    const { result } = startQuestion()
    await stream.send(progress('thinking'))
    await stream.close()
    await advance(60_000)

    expect(result.current.entries[0]).toMatchObject({ status: 'failed', errorMessage: 'Connection lost.' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('a result without chart_spec fails the entry with Connection lost instead of crashing', async () => {
    const stream = openStream()
    const { result } = startQuestion()
    const { chart_spec: _c, ...noChart } = fixtures.bar
    await stream.send(sse('result', { ...noChart, timings: { llm_ms: 1, sql_ms: 1, total_ms: 2 } }))

    expect(result.current.entries[0]).toMatchObject({ status: 'failed', errorMessage: 'Connection lost.' })
    expect(result.current.entries[0].result).toBeUndefined()
  })

  describe('the 60 s limit', () => {
    /** Like openStream, but the body errors when the request is aborted, as a real fetch does. */
    function abortableStream() {
      fetchMock.mockImplementationOnce(async (_url: string, init: RequestInit) => {
        const body = new ReadableStream<Uint8Array>({
          start: (c) =>
            init.signal?.addEventListener('abort', () => c.error(new DOMException('aborted', 'AbortError'))),
        })
        return new Response(body)
      })
    }

    it('fails a stream that never produces a result with Connection lost, and Retry works', async () => {
      abortableStream()
      const { result } = startQuestion()
      await advance(59_999)
      expect(result.current.entries[0].status).toBe('pending')
      await advance(1)
      expect(result.current.entries[0]).toMatchObject({ status: 'failed', errorMessage: 'Connection lost.' })
      expect(result.current.busy).toBe(false)

      const stream = openStream()
      act(() => result.current.retry(result.current.entries[0].id))
      await stream.send(resultFrame)
      expect(result.current.entries[0].status).toBe('answered')
    })

    it('does not fire after an answer arrived', async () => {
      const stream = openStream()
      const { result } = startQuestion()
      await stream.send(resultFrame)
      expect(vi.getTimerCount()).toBe(0)
      await advance(120_000)
      expect(result.current.entries[0].status).toBe('answered')
    })

    it('leaving the page is still ignored and clears the timer', async () => {
      abortableStream()
      const { result, unmount } = startQuestion()
      unmount()
      await advance(0)
      expect(result.current.entries[0].status).toBe('pending')
      expect(vi.getTimerCount()).toBe(0)
    })
  })

  describe('the 4 s "Starting up" text', () => {
    it('is not there at 3.9 s and appears at 4.0 s', async () => {
      openStream()
      const { result } = startQuestion()
      await advance(3900)
      expect(result.current.entries[0].statusLabel).toBeUndefined()
      await advance(100)
      expect(result.current.entries[0].statusLabel).toBe(STARTING_UP)
    })

    it('never appears when the first event comes at 3 s', async () => {
      const stream = openStream()
      const { result } = startQuestion()
      await advance(3000)
      await stream.send(progress('thinking'))
      await advance(5000)
      expect(result.current.entries[0].statusLabel).toBe(STAGE_LABELS.thinking)
    })

    it('is replaced by the stage label when an event arrives after it appeared', async () => {
      const stream = openStream()
      const { result } = startQuestion()
      await advance(4000)
      expect(result.current.entries[0].statusLabel).toBe(STARTING_UP)
      await stream.send(progress('reading_schema'))
      expect(result.current.entries[0].statusLabel).toBe(STAGE_LABELS.reading_schema)
    })

    it('does not appear after the answer arrived', async () => {
      const stream = openStream()
      const { result } = startQuestion()
      await stream.send(resultFrame)
      await advance(5000)
      expect(result.current.entries[0].statusLabel).toBeUndefined()
    })
  })

  it('unmounting aborts the fetch', () => {
    openStream()
    const { unmount } = startQuestion()
    const signal = fetchMock.mock.calls[0][1].signal as AbortSignal
    expect(signal.aborted).toBe(false)
    unmount()
    expect(signal.aborted).toBe(true)
  })
})
