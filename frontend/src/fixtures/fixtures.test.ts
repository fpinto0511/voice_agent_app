import { describe, expect, it } from 'vitest'
import { answered, errors, fixtures } from './index'

const NAMES = [
  'bar', 'bar-series', 'line-series-4', 'line-series-8', 'line-two-y',
  'value', 'table', 'table-truncated', 'no-answer', 'off-topic',
] as const
const CODES = [
  'invalid_input', 'rate_limited', 'daily_cap_reached', 'llm_unavailable',
  'no_speech', 'stt_unavailable', 'tts_unavailable', 'invalid_signature',
]

const distinct = (rows: Record<string, unknown>[], col: string) => new Set(rows.map((r) => r[col])).size

describe('fixtures', () => {
  it('has every fixture named in the issue', () => {
    expect(Object.keys(fixtures).sort()).toEqual([...NAMES].sort())
  })

  it('has one error body per contract code', () => {
    expect(Object.keys(errors).sort()).toEqual([...CODES].sort())
    for (const [code, body] of Object.entries(errors)) {
      expect(body.error.code).toBe(code)
      expect(body.error.message.length).toBeGreaterThan(0)
    }
  })

  describe.each(NAMES)('%s', (name) => {
    const f = fixtures[name]

    it('answer is at most 400 characters and rows at most 1000', () => {
      expect(f.answer.length).toBeLessThanOrEqual(400)
      expect(f.rows.length).toBeLessThanOrEqual(1000)
    })

    it('chart_spec x, y and series name columns present in rows', () => {
      const { x, y, series } = f.chart_spec
      if (f.rows.length === 0) return
      const cols = Object.keys(f.rows[0])
      for (const c of [x, ...(y ?? []), series]) {
        if (c !== undefined) expect(cols).toContain(c)
      }
    })
  })

  it('every status and chart type is one the contract allows', () => {
    for (const f of Object.values(fixtures)) {
      expect(['answered', 'no_answer', 'off_topic']).toContain(f.status)
      expect(['bar', 'line', 'value', 'table']).toContain(f.chart_spec.type)
    }
  })

  it('value has exactly 1 row', () => {
    expect(fixtures.value.rows).toHaveLength(1)
  })

  it.each(['no-answer', 'off-topic'] as const)('%s is an empty table answer', (name) => {
    const f = fixtures[name]
    expect(f.rows).toEqual([])
    expect(f.truncated).toBe(false)
    expect(f.chart_spec).toEqual({ type: 'table' })
    expect(f.status).toBe(name === 'no-answer' ? 'no_answer' : 'off_topic')
  })

  it('series fixtures have at most 12 distinct series values', () => {
    for (const name of ['bar-series', 'line-series-4', 'line-series-8'] as const) {
      const f = fixtures[name]
      expect(distinct(f.rows, f.chart_spec.series!)).toBeLessThanOrEqual(12)
    }
    expect(distinct(fixtures['bar-series'].rows, 'player')).toBe(3)
    expect(distinct(fixtures['line-series-4'].rows, 'player')).toBe(4)
  })

  it('line-series-8 has 8 distinct series values', () => {
    const f = fixtures['line-series-8']
    expect(distinct(f.rows, f.chart_spec.series!)).toBe(8)
  })

  it('table has 25 rows; table-truncated has 1000 rows and truncated: true', () => {
    expect(fixtures.table.rows).toHaveLength(25)
    expect(fixtures['table-truncated'].truncated).toBe(true)
    expect(fixtures['table-truncated'].rows).toHaveLength(1000)
  })

  it('answered lists only fixtures with status answered', () => {
    expect(answered.length).toBeGreaterThan(0)
    expect(answered.every((n) => fixtures[n].status === 'answered')).toBe(true)
  })
})
