// The only module that calls fetch (NFR-FE-14). Endpoints: docs/api-contract.md, contract A.
import { API_URL } from '../config'
import { ApiError } from './errors'

/** The `dur` of the first metric in a Server-Timing header, in ms. */
export function parseServerTiming(header: string | null): number | undefined {
  const dur = header?.split(',')[0].match(/dur=(\d+(?:\.\d+)?)/)
  return dur ? Number(dur[1]) : undefined
}

/** Parses a JSON body; every failure except an abort becomes an ApiError. */
async function readJson(response: Response) {
  try {
    return await response.json()
  } catch (error) {
    if (error instanceof TypeError) throw new ApiError('connection_lost', 'Network error')
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('http_error', 'Response was not JSON')
  }
}

/** fetch with the project's rules: no cookies, network failure -> connection_lost, error body -> ApiError. */
export async function call(path: string, init: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, credentials: 'omit' })
  } catch (error) {
    if (error instanceof TypeError) throw new ApiError('connection_lost', 'Network error')
    throw error // AbortError passes through unchanged
  }
  if (response.ok) return response

  // A body that is not JSON (an HTML 502) leaves body null; an abort still propagates.
  const body = await readJson(response).catch((error) => {
    if (error instanceof ApiError) return null
    throw error
  })
  const code = body?.error?.code
  if (typeof code === 'string') throw new ApiError(code, String(body.error.message ?? ''))
  throw new ApiError('http_error', `HTTP ${response.status}`) // e.g. an HTML 502 from Cloud Run
}

export async function getHealth(): Promise<void> {
  try {
    await fetch(`${API_URL}/health`, { credentials: 'omit' })
  } catch {
    // Only warms the backend; a failure here is not worth showing.
  }
}

export const TRANSCRIBE_TIMEOUT_MS = 30_000

export async function transcribe(
  audio: Blob,
  signal?: AbortSignal,
): Promise<{ text: string; serverTimingMs?: number }> {
  // setTimeout + AbortController, not AbortSignal.timeout: older Safari and jsdom lack it.
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, TRANSCRIBE_TIMEOUT_MS)
  const forwardAbort = () => controller.abort()
  signal?.addEventListener('abort', forwardAbort)
  try {
    const response = await call('/api/transcribe', {
      method: 'POST',
      headers: { 'Content-Type': audio.type },
      body: audio,
      signal: controller.signal,
    })
    const { text } = await readJson(response)
    return { text, serverTimingMs: parseServerTiming(response.headers.get('Server-Timing')) }
  } catch (error) {
    if (timedOut) throw new ApiError('connection_lost', 'Timed out')
    throw error
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', forwardAbort)
  }
}

/** Returns the open response: the playback hook reads the audio stream itself. */
export async function speak(
  text: string,
  signature: string | undefined,
  signal?: AbortSignal,
): Promise<{ response: Response; serverTimingMs?: number }> {
  const response = await call('/api/speak', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, signature }),
    signal,
  })
  return { response, serverTimingMs: parseServerTiming(response.headers.get('Server-Timing')) }
}
