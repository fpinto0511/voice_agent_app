import type { AskResponse, ChartSpec } from '../api/types'

type Rows = AskResponse['rows']
type Cell = Rows[number][string]

/** Dash pattern per y column: solid, dashed, dotted. Colour is never the only cue. */
const DASHES = [undefined, '8 4', '2 4']
const COLOURS = 6

/** Up to this many lines (series values x y columns) share one chart (FR-FE-26). */
export const MAX_OVERLAID = 6
/** Past this many the backend should not have sent a chart; the frontend draws the table. */
export const MAX_SERIES = 12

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

export const seriesValues = (rows: Rows, series: string) => [...new Set(rows.map((row) => String(row[series])))]

/** One chart, one panel per series value, or (too many lines) the table. Lines = series values x y columns. */
export function seriesLayout(rows: Rows, spec: ChartSpec): 'overlaid' | 'panels' | 'table' {
  if (!spec.series) return 'overlaid'
  const values = seriesValues(rows, spec.series).length
  const lines = values * (spec.y?.length ?? 1)
  if (lines > MAX_SERIES) return 'table'
  return lines > MAX_OVERLAID ? 'panels' : 'overlaid'
}

/** Long rows (one per series value and x) to wide rows: one per distinct x, a key per series value and y column. */
export function pivotSeries(rows: Rows, spec: ChartSpec): Record<string, Cell>[] {
  const x = spec.x!
  const values = seriesValues(rows, spec.series!)
  const wide = new Map<Cell, Record<string, Cell>>()
  for (const row of rows) {
    if (!wide.has(row[x])) {
      const empty: Record<string, Cell> = { [x]: row[x] }
      values.forEach((_, i) => spec.y!.forEach((column) => (empty[`${i}:${column}`] = null)))
      wide.set(row[x], empty)
    }
    const i = values.indexOf(String(row[spec.series!]))
    for (const column of spec.y!) wide.get(row[x])![`${i}:${column}`] = row[column] ?? null
  }
  return [...wide.values()]
}

/** Smallest and largest y value over all rows, so every panel gets the same y range. */
export function sharedDomain(rows: Rows, spec: ChartSpec): [number, number] {
  const numbers = rows.flatMap((row) => spec.y!.map((column) => row[column])).filter((v) => typeof v === 'number')
  return [Math.min(...numbers), Math.max(...numbers)]
}

/**
 * One entry per series value x y column, keyed like `pivotSeries`. Overlaid: colour follows the series value,
 * dash follows the y column. Panels: every line is --chart-1 and the panel title names the series value.
 */
export function seriesLines(rows: Rows, spec: ChartSpec, layout: 'overlaid' | 'panels') {
  const y = spec.y!
  return seriesValues(rows, spec.series!).flatMap((value, i) =>
    y.map((column, j) => ({
      key: `${i}:${column}`,
      seriesIndex: i,
      name: layout === 'panels' ? column : y.length > 1 ? `${value} – ${column}` : value,
      colour: `var(--chart-${layout === 'panels' ? 1 : (i % COLOURS) + 1})`,
      dash: DASHES[j % DASHES.length],
    })),
  )
}
