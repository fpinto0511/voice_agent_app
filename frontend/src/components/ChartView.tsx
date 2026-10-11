import type { AskResponse } from '../api/types'
import { BarChartView } from './BarChartView'
import { DataTable } from './DataTable'
import { LineChartView } from './LineChartView'
import { SeriesChart } from './SeriesChart'
import { seriesLayout } from './chartData'
import { ValueTile } from './ValueTile'

/** Draws `chart_spec` from `rows` as received (FR-FE-24). `table`, unknown types and unusable specs get the table. */
export function ChartView({ result }: { result: AskResponse }) {
  const { rows, chart_spec: spec } = result
  const hasAxes = Boolean(spec.x && spec.y?.length)
  switch (spec.type) {
    case 'value':
      return <ValueTile rows={rows} spec={spec} />
    case 'bar':
    case 'line': {
      const layout = seriesLayout(rows, spec)
      if (!hasAxes || layout === 'table') return <DataTable rows={rows} />
      if (spec.series) return <SeriesChart rows={rows} spec={spec} layout={layout} />
      return spec.type === 'bar' ? <BarChartView rows={rows} spec={spec} /> : <LineChartView rows={rows} spec={spec} />
    }
    default:
      return <DataTable rows={rows} />
  }
}
