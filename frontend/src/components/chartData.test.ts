import { describe, expect, it } from 'vitest'
import { fixtures } from '../fixtures'
import { chartData, seriesStyles, singleNumber } from './chartData'

describe('chartData', () => {
  it('keeps the rows in the order they came', () => {
    const { rows, chart_spec } = fixtures.bar
    expect(chartData(rows, chart_spec.x!, chart_spec.y!).map((d) => d.player)).toEqual(rows.map((r) => r.player))
  })

  it('turns each y column into a key of the same name, with the values untouched', () => {
    const { rows, chart_spec } = fixtures['line-two-y']
    const data = chartData(rows, chart_spec.x!, chart_spec.y!)
    expect(data[1]).toEqual({ season: '2021/22', goals: 31, assists: 16 })
    expect(data).toHaveLength(rows.length)
  })

  it('does not coerce or sum: a numeric string stays a string, duplicate x values stay separate', () => {
    const rows = [
      { club: 'A', goals: '7' },
      { club: 'A', goals: 3 },
    ]
    expect(chartData(rows, 'club', ['goals'])).toEqual([
      { club: 'A', goals: '7' },
      { club: 'A', goals: 3 },
    ])
  })

  it('gives null, never 0, for a missing or null y value', () => {
    const rows = [{ season: '2020', goals: 5 }, { season: '2021' }, { season: '2022', goals: null }] as never
    expect(chartData(rows, 'season', ['goals']).map((d) => d.goals)).toEqual([5, null, null])
  })

  it('drops columns that are neither x nor y', () => {
    expect(chartData([{ a: 'x', b: 1, extra: 9 }], 'a', ['b'])).toEqual([{ a: 'x', b: 1 }])
  })
})

describe('seriesStyles', () => {
  it('gives each y column the next chart colour, in y order', () => {
    expect(seriesStyles(['goals', 'assists']).map((s) => [s.key, s.colour])).toEqual([
      ['goals', 'var(--chart-1)'],
      ['assists', 'var(--chart-2)'],
    ])
  })

  it('uses solid, dashed, dotted lines for the first three columns', () => {
    const dashes = seriesStyles(['a', 'b', 'c']).map((s) => s.dash)
    expect(dashes[0]).toBeUndefined()
    expect(dashes[1]).toBeTruthy()
    expect(dashes[2]).toBeTruthy()
    expect(new Set(dashes).size).toBe(3)
  })
})

describe('singleNumber', () => {
  it('returns the one number of a one-row result', () => {
    expect(singleNumber(fixtures.value.rows, 'total_goals')).toBe(672)
  })

  it.each([
    ['no rows', [], 'n'],
    ['two rows', [{ n: 1 }, { n: 2 }], 'n'],
    ['a text cell', [{ n: 'many' }], 'n'],
    ['a null cell', [{ n: null }], 'n'],
    ['a missing column', [{ other: 1 }], 'n'],
  ])('returns null for %s', (_label, rows, column) => {
    expect(singleNumber(rows, column)).toBeNull()
  })
})
