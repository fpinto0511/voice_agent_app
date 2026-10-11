import { describe, expect, it } from 'vitest'
import { fixtures } from '../fixtures'
import type { ChartSpec } from '../api/types'
import { chartData, pivotSeries, seriesLayout, seriesLines, seriesStyles, sharedDomain, singleNumber } from './chartData'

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

const spec = (y: string[]): ChartSpec => ({ type: 'line', x: 'season', y, series: 'player' })
const long = [
  { season: '2021', player: 'Haaland', goals: 10, assists: 1 },
  { season: '2022', player: 'Haaland', goals: 20, assists: 2 },
  { season: '2022', player: 'Kane', goals: 30, assists: 3 },
  { season: '2023', player: 'Kane', goals: 40, assists: 4 },
]

describe('pivotSeries', () => {
  it('gives one wide row per distinct x, in first-seen order, with one key per series value and y column', () => {
    expect(pivotSeries(long, spec(['goals']))).toEqual([
      { season: '2021', '0:goals': 10, '1:goals': null },
      { season: '2022', '0:goals': 20, '1:goals': 30 },
      { season: '2023', '0:goals': null, '1:goals': 40 },
    ])
  })

  it('has a key for each series value times y column', () => {
    expect(Object.keys(pivotSeries(long, spec(['goals', 'assists']))[1])).toEqual([
      'season', '0:goals', '0:assists', '1:goals', '1:assists',
    ])
  })

  it('leaves a gap (null) where a series has no row for an x, never 0', () => {
    expect(pivotSeries(long, spec(['goals']))[0]['1:goals']).toBeNull()
  })
})

describe('sharedDomain', () => {
  it('is the min and max of all y values in all rows', () => {
    expect(sharedDomain(long, spec(['goals', 'assists']))).toEqual([1, 40])
  })

  it('ignores null and text cells', () => {
    expect(sharedDomain([{ y: null }, { y: 'n/a' }, { y: 5 }, { y: 9 }], { type: 'line', x: 'x', y: ['y'] })).toEqual([5, 9])
  })
})

describe('seriesLayout', () => {
  const rowsOf = (n: number) => Array.from({ length: n }, (_, i) => ({ season: '2021', player: `P${i}`, goals: i, assists: i }))

  it.each([
    [1, ['goals'], 'overlaid'],
    [6, ['goals'], 'overlaid'],
    [7, ['goals'], 'panels'],
    [12, ['goals'], 'panels'],
    [13, ['goals'], 'table'],
    [3, ['goals', 'assists'], 'overlaid'], // 6 lines
    [4, ['goals', 'assists'], 'panels'], // 8 lines, but 4 panels
    [7, ['goals', 'assists'], 'table'], // 14 lines
  ])('%i series values x y=%j is %s', (n, y, expected) => {
    expect(seriesLayout(rowsOf(n), spec(y))).toBe(expected)
  })

  it('is overlaid when there is no series', () => {
    expect(seriesLayout(long, { type: 'line', x: 'season', y: ['goals'] })).toBe('overlaid')
  })
})

describe('seriesLines', () => {
  it('colours by series value (first-seen order) and dashes by y column', () => {
    const lines = seriesLines(long, spec(['goals', 'assists']), 'overlaid')
    expect(lines.map((l) => [l.key, l.colour, l.dash])).toEqual([
      ['0:goals', 'var(--chart-1)', undefined],
      ['0:assists', 'var(--chart-1)', '8 4'],
      ['1:goals', 'var(--chart-2)', undefined],
      ['1:assists', 'var(--chart-2)', '8 4'],
    ])
  })

  it('keeps a series value on the same colour when the data re-renders with more rows', () => {
    const colourOf = (rows: typeof long, name: string) =>
      seriesLines(rows, spec(['goals']), 'overlaid').find((l) => l.name === name)!.colour
    const more = [...long, { season: '2024', player: 'Haaland', goals: 50, assists: 5 }]
    expect(colourOf(long, 'Kane')).toBe('var(--chart-2)')
    expect(colourOf(more, 'Kane')).toBe('var(--chart-2)')
    expect(colourOf(more, 'Haaland')).toBe('var(--chart-1)')
  })

  it('names a line "Haaland – goals" with two y columns and "Haaland" with one', () => {
    expect(seriesLines(long, spec(['goals', 'assists']), 'overlaid')[0].name).toBe('Haaland – goals')
    expect(seriesLines(long, spec(['goals']), 'overlaid')[0].name).toBe('Haaland')
  })

  it('uses --chart-1 for every line in panels, named by the y column', () => {
    const lines = seriesLines(long, spec(['goals', 'assists']), 'panels')
    expect(lines.every((l) => l.colour === 'var(--chart-1)')).toBe(true)
    expect(lines.map((l) => l.name)).toEqual(['goals', 'assists', 'goals', 'assists'])
  })
})
