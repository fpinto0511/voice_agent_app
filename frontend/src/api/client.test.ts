import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fixtures } from '../fixtures'
import { ApiError, userMessage } from './errors'
import { call, getHealth, parseServerTiming, speak, transcribe } from './client'

vi.mock('../config', () => ({ API_URL: 'http://api.test' }))

const fetchMock = vi.fn()
beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

const json = (body: unknown, init: ResponseInit = {}) =>
  new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' }, ...init })
const errorBody = (code: string, message = 'server message') => ({ error: { code, message } })

const post = () => call('/api/ask', { method: 'POST' })

describe('call', () => {
  it('sends the request to the API URL without cookies', async () => {
    fetchMock.mockResolvedValue(json(fixtures.bar))
    const signal = new AbortController().signal
    await call('/api/ask', { method: 'POST', signal })

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/ask')
    expect(init.credentials).toBe('omit')
    expect(init.signal).toBe(signal)
  })

  it.each([
    ['invalid_input', 422],
    ['rate_limited', 429],
    ['daily_cap_reached', 503],
    ['llm_unavailable', 502],
    ['no_speech', 422],
    ['stt_unavailable', 502],
    ['tts_unavailable', 502],
    ['invalid_signature', 403],
  ])('an error body with code %s becomes an ApiError with that code', async (code, status) => {
    fetchMock.mockResolvedValue(json(errorBody(code), { status }))
    const error = await post().catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe(code)
  })

  it('keeps the server message for daily_cap_reached', async () => {
    fetchMock.mockResolvedValue(json(errorBody('daily_cap_reached', 'Back tomorrow!'), { status: 503 }))
    const error = await post().catch((e) => e)
    expect(userMessage(error)).toBe('Back tomorrow!')
  })

  it('an unknown code shows the generic message only', async () => {
    fetchMock.mockResolvedValue(json(errorBody('wat', 'boom at line 3'), { status: 500 }))
    const text = userMessage(await post().catch((e) => e))
    expect(text).toBe('Something went wrong. Try again.')
    expect(text).not.toContain('wat')
    expect(text).not.toContain('boom')
  })

  it('a network failure becomes connection_lost', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    const error = await post().catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('connection_lost')
  })

  it('an HTML 502 body gets the generic message', async () => {
    fetchMock.mockResolvedValue(new Response('<html>Bad Gateway</html>', { status: 502 }))
    const error = await post().catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(userMessage(error)).toBe('Something went wrong. Try again.')
  })

  it('an aborted request rejects with AbortError and is not mapped', async () => {
    fetchMock.mockRejectedValue(new DOMException('aborted', 'AbortError'))
    const error = await post().catch((e) => e)
    expect(error).not.toBeInstanceOf(ApiError)
    expect(error.name).toBe('AbortError')
  })
})

describe('reading the response body', () => {
  const abort = () => new DOMException('aborted', 'AbortError')
  const bodyFails = (status: number, error: unknown) => {
    const response = new Response('x', { status })
    vi.spyOn(response, 'json').mockRejectedValue(error)
    return response
  }

  it('rethrows AbortError when the abort happens while reading an error body', async () => {
    fetchMock.mockResolvedValue(bodyFails(502, abort()))
    const error = await post().catch((e) => e)
    expect(error).not.toBeInstanceOf(ApiError)
    expect(error.name).toBe('AbortError')
  })

  it('maps a 200 with a non-JSON body to the generic message', async () => {
    fetchMock.mockResolvedValue(new Response('<html>hi</html>', { status: 200 }))
    const error = await transcribe(new Blob(['a'], { type: 'audio/webm' })).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(userMessage(error)).toBe('Something went wrong. Try again.')
  })

  it('maps a network drop while reading the body to connection_lost', async () => {
    fetchMock.mockResolvedValue(bodyFails(200, new TypeError('terminated')))
    const error = await transcribe(new Blob(['a'], { type: 'audio/webm' })).catch((e) => e)
    expect(error.code).toBe('connection_lost')
  })

  it('rethrows AbortError when the abort happens while reading a success body', async () => {
    fetchMock.mockResolvedValue(bodyFails(200, abort()))
    const error = await transcribe(new Blob(['a'], { type: 'audio/webm' })).catch((e) => e)
    expect(error.name).toBe('AbortError')
  })
})

describe('transcribe', () => {
  it('sends the blob as the body with its own content type and reads Server-Timing', async () => {
    fetchMock.mockResolvedValue(json({ text: 'hello' }, { headers: { 'Server-Timing': 'total;dur=900' } }))
    const blob = new Blob(['audio'], { type: 'audio/webm' })
    const result = await transcribe(blob)

    expect(result).toEqual({ text: 'hello', serverTimingMs: 900 })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/transcribe')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(blob)
    expect(init.headers['Content-Type']).toBe('audio/webm')
    expect(init.credentials).toBe('omit')
  })

  it('has serverTimingMs undefined, never 0, without the header', async () => {
    fetchMock.mockResolvedValue(json({ text: 'hello' }))
    const result = await transcribe(new Blob(['a'], { type: 'audio/webm' }))
    expect(result.serverTimingMs).toBeUndefined()
  })

  it('maps an error body like ask does', async () => {
    fetchMock.mockResolvedValue(json(errorBody('no_speech'), { status: 422 }))
    const error = await transcribe(new Blob(['a'], { type: 'audio/webm' })).catch((e) => e)
    expect(error.code).toBe('no_speech')
  })

  describe('30 s timeout', () => {
    const clip = () => new Blob(['a'], { type: 'audio/webm' })
    /** A fetch that never answers but rejects like the real one when its signal aborts. */
    const stalledFetch = () =>
      fetchMock.mockImplementation(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) =>
            init.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError'))),
          ),
      )
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    it('rejects with connection_lost when the server never answers', async () => {
      stalledFetch()
      const pending = transcribe(clip()).catch((e) => e)
      await vi.advanceTimersByTimeAsync(29_999)
      expect(vi.getTimerCount()).toBe(1)
      await vi.advanceTimersByTimeAsync(1)
      const error = await pending
      expect(error).toBeInstanceOf(ApiError)
      expect(error.code).toBe('connection_lost')
    })

    it('leaves no timer running after a normal fast call', async () => {
      fetchMock.mockResolvedValue(json({ text: 'hello' }))
      await transcribe(clip())
      expect(vi.getTimerCount()).toBe(0)
    })

    it('still passes the caller\'s abort through as AbortError', async () => {
      stalledFetch()
      const caller = new AbortController()
      const pending = transcribe(clip(), caller.signal).catch((e) => e)
      caller.abort()
      const error = await pending
      expect(error.name).toBe('AbortError')
      expect(vi.getTimerCount()).toBe(0)
    })
  })
})

describe('parseServerTiming', () => {
  it('returns the dur of the first metric', () => {
    expect(parseServerTiming('a;dur=12.5, b;dur=3')).toBe(12.5)
  })
  it('returns undefined without a dur, for an empty string and for null', () => {
    expect(parseServerTiming('a')).toBeUndefined()
    expect(parseServerTiming('')).toBeUndefined()
    expect(parseServerTiming(null)).toBeUndefined()
  })
})

describe('speak', () => {
  it('posts text and signature and returns the response with the timing', async () => {
    const audio = new Response('mp3', { headers: { 'Server-Timing': 'tts;dur=350' } })
    fetchMock.mockResolvedValue(audio)
    const result = await speak('Hello', 'abc123')

    expect(result.response).toBe(audio)
    expect(result.serverTimingMs).toBe(350)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/speak')
    expect(init.method).toBe('POST')
    expect(init.headers['Content-Type']).toBe('application/json')
    expect(init.body).toBe(JSON.stringify({ text: 'Hello', signature: 'abc123' }))
    expect(init.credentials).toBe('omit')
  })

  it('leaves the signature key out when it is undefined', async () => {
    fetchMock.mockResolvedValue(new Response('mp3'))
    await speak('Hello', undefined)
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ text: 'Hello' })
  })

  it('throws an ApiError for an error response', async () => {
    fetchMock.mockResolvedValue(json(errorBody('tts_unavailable'), { status: 502 }))
    const error = await speak('Hello', undefined).catch((e) => e)
    expect(error.code).toBe('tts_unavailable')
  })
})

describe('getHealth', () => {
  it('calls GET /health', async () => {
    fetchMock.mockResolvedValue(json({ status: 'ok' }))
    await getHealth()
    expect(fetchMock.mock.calls[0][0]).toBe('http://api.test/health')
  })

  it('does not throw when fetch rejects', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(getHealth()).resolves.toBeUndefined()
  })

  it('does not throw on a 500', async () => {
    fetchMock.mockResolvedValue(new Response('oops', { status: 500 }))
    await expect(getHealth()).resolves.toBeUndefined()
  })
})
