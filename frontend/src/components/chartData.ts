import type { AskResponse } from '../api/types'

type Rows = AskResponse['rows']
type Cell = Rows[number][string]

/** Dash pattern per y column: solid, dashed, dotted. Colour is never the only cue. */
const DASHES = [undefined, '8 4', '2 4']
const COLOURS = 6

/** Recharts data from `rows`: same order, no sums or sorting. A missing y value is a gap (null), never 0. */
export function chartData(rows: Rows, x: string, y: string[]): Record<string, Cell>[] {
  return rows.map((row) => {
    const point: Record<string, Cell> = { [x]: row[x] }
    for (const column of y) point[column] = row[column] ?? null
    return point
  })
}

/** One entry per y column: the next `--chart-n` colour and the next dash pattern. */
export function seriesStyles(y: string[]) {
  return y.map((key, i) => ({ key, colour: `var(--chart-${(i % COLOURS) + 1})`, dash: DASHES[i % DASHES.length] }))
}

/** The number for a `value` tile, or null when the result is not exactly one number. */
export function singleNumber(rows: Rows, column: string): number | null {
  const cell = rows.length === 1 ? rows[0][column] : null
  return typeof cell === 'number' ? cell : null
}
