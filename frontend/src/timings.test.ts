import { describe, expect, it } from 'vitest'
import { formatTimings } from './timings'

describe('formatTimings', () => {
  it('joins all three parts', () => {
    expect(formatTimings({ heardMs: 900, answeredMs: 2400, audioAfterMs: 4100 })).toBe(
      'Heard in 0.9 s · Answered in 2.4 s · Audio after 4.1 s',
    )
  })

  it('leaves out Heard on the text path', () => {
    expect(formatTimings({ answeredMs: 2400, audioAfterMs: 4100 })).toBe('Answered in 2.4 s · Audio after 4.1 s')
  })

  it('leaves out Audio after when there is no audio', () => {
    expect(formatTimings({ heardMs: 900, answeredMs: 2400 })).toBe('Heard in 0.9 s · Answered in 2.4 s')
  })

  it('shows only Answered when that is all there is', () => {
    expect(formatTimings({ answeredMs: 2400 })).toBe('Answered in 2.4 s')
  })

  it('returns null when nothing is known', () => {
    expect(formatTimings({})).toBeNull()
  })

  it('treats 0 as a real number and undefined as missing', () => {
    expect(formatTimings({ answeredMs: 0 })).toBe('Answered in 0.0 s')
    expect(formatTimings({ answeredMs: undefined })).toBeNull()
  })

  it.each([
    [949, '0.9 s'],
    [950, '1.0 s'],
    [12340, '12.3 s'],
  ])('rounds %i ms to %s, half up', (ms, text) => {
    expect(formatTimings({ answeredMs: ms })).toBe(`Answered in ${text}`)
  })
})
