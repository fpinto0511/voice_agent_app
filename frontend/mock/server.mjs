// Mock backend for developing the UI without the real one (`npm run mock`). node:http only.
// Scenarios are chosen by the question text: see the table below and the Commands section of CLAUDE.md.
import { createReadStream, readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { fileURLToPath } from 'node:url'

const fixtureFile = (name) => new URL(`../src/fixtures/${name}.json`, import.meta.url)
const fixture = (name) => JSON.parse(readFileSync(fixtureFile(name), 'utf8'))
const SILENCE = new URL('./silence.mp3', import.meta.url)

// HTTP status per error code (docs/api-contract.md).
const STATUS = {
  invalid_input: 422, rate_limited: 429, daily_cap_reached: 503, llm_unavailable: 502,
  no_speech: 422, stt_unavailable: 502, tts_unavailable: 502, invalid_signature: 403,
}

// The example questions (chips) and the fixture each one returns.
const EXAMPLES = {
  'Who scored the most goals in the league last season?': 'bar',
  'Compare Haaland, Mbappé and Kane goals per season': 'bar-series',
  'How many goals did Messi score in total?': 'value',
  "Show Salah's goals and assists per season": 'line-two-y',
  'List the 25 most valuable players': 'table',
}
const DEFAULT_QUESTION = Object.keys(EXAMPLES)[0]
const TIMINGS = { llm_ms: 1200, sql_ms: 40, total_ms: 1300 }
const STAGES = ['thinking', 'reading_schema', 'running_query', 'writing_answer']

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const sendJson = (res, status, body) => {
  res.writeHead(status, { 'content-type': 'application/json' })
  res.end(JSON.stringify(body))
}
const sendError = (res, code) => sendJson(res, STATUS[code], fixture(`error-${code}`))
// Returns the parsed JSON body, or null when it is not valid JSON.
const readJson = async (req) => {
  try {
    return JSON.parse((await readBody(req)) || '{}')
  } catch {
    return null
  }
}
const readBody = async (req) => {
  const chunks = []
  for await (const c of req) chunks.push(c)
  return Buffer.concat(chunks).toString('utf8')
}

/** Turns a question into what to send: a fixture, an error code, or a special behaviour. */
function pickScenario(question) {
  if (!question || question.length > 300) return { error: 'invalid_input' }
  if (!question.startsWith('scenario:')) return { fixture: EXAMPLES[question] ?? 'bar' }
  const name = question.slice('scenario:'.length)
  if (name.startsWith('error-') && name.slice(6) in STATUS) return { error: name.slice(6) }
  if (name === 'slow') return { fixture: 'bar', slow: true }
  if (name === 'stream-drop') return { fixture: 'bar', drop: true }
  // /speak has no memory of the question, so the answer text carries the marker.
  if (name === 'tts-fail') return { fixture: 'bar', answerPrefix: 'scenario:tts-fail ' }
  if (!/^[a-z0-9-]+$/.test(name)) return { error: 'invalid_input' } // no path tricks
  try {
    fixture(name)
    return { fixture: name }
  } catch {
    return { error: 'invalid_input' }
  }
}

export function startServer({
  port = Number(process.env.MOCK_PORT ?? 8000),
  allowedOrigins = ['http://localhost:5173'],
  delayMs = 400, // pause between progress events
  slowMs = 5000, // scenario:slow
  transcribe = process.env.MOCK_TRANSCRIBE, // no_speech | stt_unavailable
} = {}) {
  const server = createServer(async (req, res) => {
    const origin = req.headers.origin
    if (allowedOrigins.includes(origin)) {
      res.setHeader('access-control-allow-origin', origin)
      res.setHeader('access-control-expose-headers', 'Server-Timing')
      res.setHeader('vary', 'Origin')
    }
    const path = new URL(req.url, 'http://mock').pathname

    if (req.method === 'OPTIONS') {
      res.writeHead(204, {
        'access-control-allow-methods': 'GET, POST, OPTIONS',
        'access-control-allow-headers': 'content-type, accept',
      })
      return res.end()
    }
    if (req.method === 'GET' && path === '/health') return sendJson(res, 200, { status: 'ok' })
    if (req.method !== 'POST') return sendJson(res, 404, { error: { code: 'not_found', message: 'Not found' } })

    if (path === '/api/transcribe') {
      await readBody(req)
      await sleep(delayMs)
      if (transcribe in STATUS) return sendError(res, transcribe)
      res.setHeader('server-timing', 'stt;dur=420')
      return sendJson(res, 200, { text: DEFAULT_QUESTION })
    }

    if (path === '/api/speak') {
      const body = await readJson(req)
      if (!body) return sendError(res, 'invalid_input')
      const { text } = body
      if (text?.startsWith('scenario:tts-fail')) return sendError(res, 'tts_unavailable')
      res.writeHead(200, { 'content-type': 'audio/mpeg', 'server-timing': 'tts;dur=350' })
      return createReadStream(SILENCE).pipe(res)
    }

    if (path === '/api/ask') {
      const request = await readJson(req)
      if (!request) return sendError(res, 'invalid_input')
      const scenario = pickScenario(request.question)
      if (scenario.error) return sendError(res, scenario.error)

      const body = fixture(scenario.fixture)
      if (scenario.answerPrefix) body.answer = scenario.answerPrefix + body.answer
      if (!req.headers.accept?.includes('text/event-stream')) {
        if (scenario.drop) return res.destroy()
        if (scenario.slow) await sleep(slowMs)
        return sendJson(res, 200, body)
      }

      res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache' })
      const send = (event, data) => res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`)
      if (scenario.slow) await sleep(slowMs)
      for (const [i, stage] of STAGES.entries()) {
        send('progress', { stage, step: i + 1 })
        await sleep(delayMs)
        if (scenario.drop && i === 1) return res.end() // no terminal event
      }
      send('result', { ...body, timings: TIMINGS })
      return res.end()
    }

    sendJson(res, 404, { error: { code: 'not_found', message: 'Not found' } })
  })
  return new Promise((resolve) => server.listen(port, () => resolve(server)))
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const server = await startServer()
  console.log(`mock backend on http://localhost:${server.address().port}`)
}
