import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fixtures } from '../fixtures'
import { askStream } from './askStream'
import { ApiError } from './errors'

vi.mock('../config', () => ({ API_URL: 'http://api.test' }))

const fetchMock = vi.fn()
beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

const timings = { llm_ms: 900, sql_ms: 40, total_ms: 1200 }
const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
const progress = (stage: string, step = 1) => sse('progress', { stage, step })
const result = sse('result', { ...fixtures.bar, timings })

/** A 200 response whose body arrives as the given chunks. */
function streamOf(...chunks: string[]) {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  return new Response(body, { headers: { 'content-type': 'text/event-stream' } })
}

describe('askStream', () => {
  it('posts the question as JSON with Accept: text/event-stream', async () => {
    fetchMock.mockResolvedValue(streamOf(result))
    const signal = new AbortController().signal
    await askStream('Who scored most?', () => {}, signal)

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/ask')
    expect(init.method).toBe('POST')
    expect(init.headers.Accept).toBe('text/event-stream')
    expect(init.headers['Content-Type']).toBe('application/json')
    expect(init.body).toBe(JSON.stringify({ question: 'Who scored most?' }))
    expect(init.credentials).toBe('omit')
    expect(init.signal).toBe(signal)
  })

  it('calls onProgress for each progress event and resolves with the result payload', async () => {
    fetchMock.mockResolvedValue(streamOf(progress('thinking', 1), progress('running_query', 2), result))
    const onProgress = vi.fn()

    const payload = await askStream('q', onProgress)

    expect(onProgress.mock.calls).toEqual([['thinking', 1], ['running_query', 2]])
    expect(payload).toEqual({ ...fixtures.bar, timings })
  })

  it('reads a frame that arrives in two chunks', async () => {
    const whole = progress('thinking') + result
    fetchMock.mockResolvedValue(streamOf(whole.slice(0, 30), whole.slice(30)))
    const onProgress = vi.fn()

    await askStream('q', onProgress)

    expect(onProgress).toHaveBeenCalledWith('thinking', 1)
  })

  it('ignores an unknown event name', async () => {
    fetchMock.mockResolvedValue(streamOf(sse('mystery', {}), result))
    await expect(askStream('q', () => {})).resolves.toMatchObject({ status: 'answered' })
  })

  it('ignores everything after the terminal event', async () => {
    fetchMock.mockResolvedValue(streamOf(result, progress('thinking'), sse('error', { code: 'llm_unavailable', message: '' })))
    const onProgress = vi.fn()

    await expect(askStream('q', onProgress)).resolves.toMatchObject({ status: 'answered' })
    expect(onProgress).not.toHaveBeenCalled()
  })

  it('rejects with the ApiError of an error event', async () => {
    fetchMock.mockResolvedValue(streamOf(progress('thinking'), sse('error', { code: 'llm_unavailable', message: 'raw' })))
    const error = await askStream('q', () => {}).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('llm_unavailable')
  })

  it('rejects with connection_lost when the stream ends without a terminal event', async () => {
    fetchMock.mockResolvedValue(streamOf(progress('thinking')))
    const error = await askStream('q', () => {}).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('connection_lost')
  })

  it('rejects with connection_lost when the body breaks in the middle', async () => {
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(progress('thinking')))
        controller.error(new TypeError('network error'))
      },
    })
    fetchMock.mockResolvedValue(new Response(body))
    const error = await askStream('q', () => {}).catch((e) => e)
    expect(error.code).toBe('connection_lost')
  })

  it('turns a pre-check HTTP error into the same ApiError as a JSON ask', async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ error: { code: 'rate_limited', message: 'x' } }), { status: 429 }),
    )
    const error = await askStream('q', () => {}).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('rate_limited')
  })

  it('rejects with connection_lost when fetch itself fails', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    const error = await askStream('q', () => {}).catch((e) => e)
    expect(error.code).toBe('connection_lost')
  })

  describe('a malformed stream becomes connection_lost, never a raw error (FR-FE-52)', () => {
    const lost = async (frame: string) => {
      fetchMock.mockResolvedValue(streamOf(frame))
      return askStream('q', () => {}).catch((e) => e)
    }
    const { chart_spec: _c, ...noChart } = fixtures.bar
    const { rows: _r, ...noRows } = fixtures.bar

    it.each([
      ['a result without chart_spec', sse('result', { ...noChart, timings })],
      ['a result without rows', sse('result', { ...noRows, timings })],
      ['a result without timings', sse('result', fixtures.bar)],
      ['a result that is not an object', sse('result', 'oops')],
      ['a result that is null', sse('result', null)],
      ['a result whose data is not JSON', 'event: result\ndata: {oops\n\n'],
      ['a progress event whose data is not JSON', 'event: progress\ndata: {oops\n\n'],
      ['an error event whose data is not JSON', 'event: error\ndata: {oops\n\n'],
    ])('%s', async (_name, frame) => {
      const error = await lost(frame)
      expect(error).toBeInstanceOf(ApiError)
      expect(error.code).toBe('connection_lost')
    })

    it('still accepts an unknown chart type (the chart view falls back to a table)', async () => {
      const odd = { ...fixtures.bar, chart_spec: { type: 'pie' }, timings }
      fetchMock.mockResolvedValue(streamOf(sse('result', odd)))
      await expect(askStream('q', () => {})).resolves.toMatchObject({ status: 'answered' })
    })
  })
})
