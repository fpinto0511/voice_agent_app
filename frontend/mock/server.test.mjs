// @vitest-environment node
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { startServer } from './server.mjs'

const fixture = (name) => JSON.parse(readFileSync(new URL(`../src/fixtures/${name}.json`, import.meta.url), 'utf8'))
const ORIGIN = 'http://localhost:5173'

let server
let base
beforeAll(async () => {
  server = await startServer({ port: 0, delayMs: 0, slowMs: 50 })
  base = `http://localhost:${server.address().port}`
})
afterAll(() => server.close())

const ask = (question, headers = {}) =>
  fetch(`${base}/api/ask`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', ...headers },
    body: JSON.stringify({ question }),
  })

// Parses "event: x\ndata: {...}\n\n" frames.
const frames = (text) =>
  text.split('\n\n').filter(Boolean).map((f) => {
    const [event, data] = f.split('\n')
    expect(event).toMatch(/^event: \w+$/)
    expect(data).toMatch(/^data: /)
    return { event: event.slice(7), data: JSON.parse(data.slice(6)) }
  })

describe('mock server', () => {
  it('/health returns ok', async () => {
    const res = await fetch(`${base}/health`)
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({ status: 'ok' })
  })

  it('/api/ask with scenario:bar-series returns that fixture', async () => {
    const res = await ask('scenario:bar-series')
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual(fixture('bar-series'))
  })

  it('an example question returns an answered fixture', async () => {
    const body = await (await ask('How many goals did Messi score in total?')).json()
    expect(body).toEqual(fixture('value'))
  })

  it('the SSE form sends progress frames, then result', async () => {
    const res = await ask('scenario:bar', { accept: 'text/event-stream' })
    expect(res.headers.get('content-type')).toContain('text/event-stream')
    const fs = frames(await res.text())
    expect(fs.length).toBeGreaterThanOrEqual(2)
    expect(fs[0].event).toBe('progress')
    expect(fs.at(-1).event).toBe('result')
    expect(fs.at(-1).data).toMatchObject({ ...fixture('bar'), timings: expect.any(Object) })
    expect(fs.slice(0, -1).every((f) => f.event === 'progress')).toBe(true)
  })

  it('scenario:error-rate_limited returns 429 with the error body', async () => {
    const res = await ask('scenario:error-rate_limited')
    expect(res.status).toBe(429)
    expect(await res.json()).toEqual({ error: { code: 'rate_limited', message: expect.any(String) } })
  })

  it('every error code has the status from the contract table', async () => {
    const expected = {
      invalid_input: 422, rate_limited: 429, daily_cap_reached: 503, llm_unavailable: 502,
      no_speech: 422, stt_unavailable: 502, tts_unavailable: 502, invalid_signature: 403,
    }
    for (const [code, status] of Object.entries(expected)) {
      expect((await ask(`scenario:error-${code}`)).status, code).toBe(status)
    }
  })

  it('rejects an empty or over-long question like the real API', async () => {
    expect((await ask('')).status).toBe(422)
    expect((await ask('x'.repeat(301))).status).toBe(422)
  })

  it('a malformed JSON body gets invalid_input instead of crashing the mock', async () => {
    for (const path of ['/api/ask', '/api/speak']) {
      const res = await fetch(base + path, { method: 'POST', body: '{not json' })
      expect(res.status, path).toBe(422)
      expect((await res.json()).error.code).toBe('invalid_input')
    }
    expect((await fetch(base + '/health')).status).toBe(200)
  })

  it('a scenario name cannot reach files outside the fixtures', async () => {
    const res = await ask('scenario:../../package')
    expect(res.status).toBe(422)
  })

  it('scenario:stream-drop ends with no result or error frame', async () => {
    const res = await ask('scenario:stream-drop', { accept: 'text/event-stream' })
    const events = frames(await res.text()).map((f) => f.event)
    expect(events).not.toContain('result')
    expect(events).not.toContain('error')
  })

  it('scenario:slow waits before the first event', async () => {
    const start = Date.now()
    const res = await ask('scenario:slow', { accept: 'text/event-stream' })
    await res.text()
    expect(Date.now() - start).toBeGreaterThanOrEqual(45)
  })

  it('an allowed origin gets CORS headers and Server-Timing is exposed', async () => {
    const res = await fetch(`${base}/health`, { headers: { origin: ORIGIN } })
    expect(res.headers.get('access-control-allow-origin')).toBe(ORIGIN)
    expect(res.headers.get('access-control-expose-headers')).toContain('Server-Timing')
  })

  it('another origin gets neither', async () => {
    const res = await fetch(`${base}/health`, { headers: { origin: 'http://evil.example' } })
    expect(res.headers.get('access-control-allow-origin')).toBeNull()
    expect(res.headers.get('access-control-expose-headers')).toBeNull()
  })

  it('answers a preflight for the allowed origin', async () => {
    const res = await fetch(`${base}/api/ask`, {
      method: 'OPTIONS',
      headers: { origin: ORIGIN, 'access-control-request-method': 'POST' },
    })
    expect(res.status).toBe(204)
    expect(res.headers.get('access-control-allow-methods')).toContain('POST')
  })

  it('/api/transcribe returns a fixed question and Server-Timing', async () => {
    const res = await fetch(`${base}/api/transcribe`, { method: 'POST', body: new Uint8Array([1, 2, 3]) })
    expect(res.status).toBe(200)
    expect((await res.json()).text.length).toBeGreaterThan(0)
    expect(res.headers.get('server-timing')).toMatch(/dur=/)
  })

  it('/api/speak returns audio/mpeg bytes equal to silence.mp3', async () => {
    const res = await fetch(`${base}/api/speak`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ text: 'hello' }),
    })
    expect(res.headers.get('content-type')).toBe('audio/mpeg')
    expect(res.headers.get('server-timing')).toMatch(/dur=/)
    const bytes = Buffer.from(await res.arrayBuffer())
    expect(bytes.equals(readFileSync(new URL('./silence.mp3', import.meta.url)))).toBe(true)
  })

  it('/api/speak fails with tts_unavailable for the tts-fail scenario answer', async () => {
    const body = await (await ask('scenario:tts-fail')).json()
    const res = await fetch(`${base}/api/speak`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ text: body.answer }),
    })
    expect(res.status).toBe(502)
    expect((await res.json()).error.code).toBe('tts_unavailable')
  })
})

describe('forced transcribe errors', () => {
  it.each([['no_speech', 422], ['stt_unavailable', 502]])('MOCK_TRANSCRIBE=%s returns %i', async (code, status) => {
    const s = await startServer({ port: 0, delayMs: 0, transcribe: code })
    const res = await fetch(`http://localhost:${s.address().port}/api/transcribe`, { method: 'POST', body: 'x' })
    expect(res.status).toBe(status)
    expect((await res.json()).error.code).toBe(code)
    s.close()
  })
})
