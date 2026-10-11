import type { AskResponse } from '../api/types'
import { DataTable } from './DataTable'

/**
 * Draws `chart_spec` (FR-FE-24). Only `table` and unknown types are drawn so far; the chart
 * issues (#36, #37) replace the `value`, `bar` and `line` branch and nothing else changes.
 */
export function ChartView({ result }: { result: AskResponse }) {
  switch (result.chart_spec.type) {
    case 'value':
    case 'bar':
    case 'line':
      // Chart slot (#36). Until then "Show data" is the only way to see these rows.
      return null
    default:
      return <DataTable rows={result.rows} />
  }
}
