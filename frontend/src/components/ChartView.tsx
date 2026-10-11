import type { AskResponse } from '../api/types'
import { BarChartView } from './BarChartView'
import { DataTable } from './DataTable'
import { LineChartView } from './LineChartView'
import { ValueTile } from './ValueTile'

/** Draws `chart_spec` from `rows` as received (FR-FE-24). `table`, unknown types and unusable specs get the table. */
export function ChartView({ result }: { result: AskResponse }) {
  const { rows, chart_spec: spec } = result
  const hasAxes = Boolean(spec.x && spec.y?.length)
  switch (spec.type) {
    case 'value':
      return <ValueTile rows={rows} spec={spec} />
    case 'bar':
      return hasAxes ? <BarChartView rows={rows} spec={spec} /> : <DataTable rows={rows} />
    case 'line':
      return hasAxes ? <LineChartView rows={rows} spec={spec} /> : <DataTable rows={rows} />
    default:
      return <DataTable rows={rows} />
  }
}
