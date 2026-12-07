import { describe, expect, it } from 'vitest'
import { parseSse } from './sse'

const frame = 'event: progress\ndata: {"stage":"thinking","step":1}\n\n'

describe('parseSse', () => {
  it('reads one complete frame', () => {
    expect(parseSse(frame)).toEqual({ events: [{ event: 'progress', data: '{"stage":"thinking","step":1}' }], rest: '' })
  })

  it('keeps an incomplete frame as rest, and finishes it when the next chunk arrives', () => {
    const first = parseSse(frame.slice(0, 20))
    expect(first).toEqual({ events: [], rest: frame.slice(0, 20) })
    expect(parseSse(first.rest + frame.slice(20)).events).toHaveLength(1)
  })

  it('handles a split inside the data line', () => {
    const cut = frame.indexOf('"stage"') + 3
    const first = parseSse(frame.slice(0, cut))
    const second = parseSse(first.rest + frame.slice(cut))
    expect(second.events).toEqual([{ event: 'progress', data: '{"stage":"thinking","step":1}' }])
  })

  it('reads two frames from one chunk', () => {
    const second = 'event: result\ndata: {"a":1}\n\n'
    expect(parseSse(frame + second).events.map((e) => e.event)).toEqual(['progress', 'result'])
  })

  it('accepts CRLF line endings', () => {
    const crlf = 'event: error\r\ndata: {"code":"x"}\r\n\r\n'
    expect(parseSse(crlf)).toEqual({ events: [{ event: 'error', data: '{"code":"x"}' }], rest: '' })
  })

  it('ignores comment lines', () => {
    expect(parseSse(': keep-alive\n\n' + frame).events).toHaveLength(1)
  })

  it('keeps the rest after the last blank line', () => {
    expect(parseSse(frame + 'event: res').rest).toBe('event: res')
  })
})
