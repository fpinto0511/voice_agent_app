import { describe, expect, it } from 'vitest'
import { ApiError, userMessage } from './errors'

const GENERIC = 'Something went wrong. Try again.'

describe('userMessage', () => {
  it.each([
    ['rate_limited', "You're asking too fast. Wait a minute and try again."],
    ['llm_unavailable', 'The analyst is unavailable right now. Try again.'],
    ['invalid_input', 'That question is too long or empty.'],
    ['connection_lost', 'Connection lost.'],
    ['no_speech', "I didn't catch that, try again"],
    ['stt_unavailable', "I couldn't process the audio, try typing"],
  ])('%s', (code, text) => {
    expect(userMessage(new ApiError(code, 'raw server text'))).toBe(text)
  })

  it('daily_cap_reached shows the server message verbatim', () => {
    expect(userMessage(new ApiError('daily_cap_reached', 'Back tomorrow!'))).toBe('Back tomorrow!')
  })

  it.each(['tts_unavailable', 'invalid_signature'])('%s gets the generic message', (code) => {
    expect(userMessage(new ApiError(code, 'raw'))).toBe(GENERIC)
  })

  it('an unknown code gets the generic message and leaks neither code nor raw text', () => {
    const text = userMessage(new ApiError('wat', 'stack trace here'))
    expect(text).toBe(GENERIC)
    expect(text).not.toContain('wat')
    expect(text).not.toContain('stack trace')
  })
})
