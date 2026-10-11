import type { AskResponse, ChartSpec } from '../api/types'

type Rows = AskResponse['rows']
type Cell = Rows[number][string]

/** Dash pattern per y column: solid, dashed, dotted. Colour is never the only cue. */
const DASHES = [undefined, '8 4', '2 4']
const COLOURS = 6

/** Up to this many lines (series values x y columns) share one chart (FR-FE-26); more get the table. */
export const MAX_SERIES = 12

/** Recharts data from `rows`: same order, no sums or sorting. A missing y value is a gap (null), never 0. */
export function chartData(rows: Rows, x: string, y: string[]): Record<string, Cell>[] {
  return rows.map((row) => {
    const point: Record<string, Cell> = { [x]: row[x] }
    for (const column of y) point[column] = row[column] ?? null
    return point
  })
}

/** One line (or bar group) of a chart: its data key, the name shown in the legend and tooltip, colour and dash. */
export interface PlotLine {
  key: string
  name: string
  colour: string
  dash?: string
}

/** One entry per y column: the next `--chart-n` colour and the next dash pattern. */
export function seriesStyles(y: string[]): PlotLine[] {
  return y.map((key, i) => ({ key, name: key, colour: `var(--chart-${(i % COLOURS) + 1})`, dash: DASHES[i % DASHES.length] }))
}

const BASE_HEIGHT = 280
const FREE_LINES = 4 // up to this many lines fit the base height
const PER_LINE = 12
const MAX_HEIGHT = 460

/** Chart height in px: the base for a few lines, then a little more for each extra line, up to a cap. */
export const chartHeight = (lineCount: number) =>
  Math.min(MAX_HEIGHT, BASE_HEIGHT + PER_LINE * Math.max(0, lineCount - FREE_LINES))

/** The number for a `value` tile, or null when the result is not exactly one number. */
export function singleNumber(rows: Rows, column: string): number | null {
  const cell = rows.length === 1 ? rows[0][column] : null
  return typeof cell === 'number' ? cell : null
}

export const seriesValues = (rows: Rows, series: string) => [...new Set(rows.map((row) => String(row[series])))]

/** One chart, or (too many lines) the table. Lines = series values x y columns. */
export function seriesLayout(rows: Rows, spec: ChartSpec): 'overlaid' | 'table' {
  if (!spec.series) return 'overlaid'
  const lines = seriesValues(rows, spec.series).length * (spec.y?.length ?? 1)
  return lines > MAX_SERIES ? 'table' : 'overlaid'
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

/**
 * One entry per series value x y column, keyed like `pivotSeries`. Colour follows the series value. Dash follows the
 * y column; with one y column it follows the group of six series instead, so 12 lines stay apart (the colours repeat).
 */
export function seriesLines(rows: Rows, spec: ChartSpec) {
  const y = spec.y!
  return seriesValues(rows, spec.series!).flatMap((value, i) =>
    y.map((column, j) => ({
      key: `${i}:${column}`,
      name: y.length > 1 ? `${value} – ${column}` : value,
      colour: `var(--chart-${(i % COLOURS) + 1})`,
      dash: DASHES[(y.length > 1 ? j : Math.floor(i / COLOURS)) % DASHES.length],
    })),
  )
}
