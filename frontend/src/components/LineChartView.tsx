import type { AskResponse } from '../api/types'
import { MultiChart } from './MultiChart'
import { chartData, seriesStyles } from './chartData'

/** One line per y column, each ending in its name so colour is not the only cue. */
export function LineChartView({ rows, spec }: { rows: AskResponse['rows']; spec: AskResponse['chart_spec'] }) {
  return (
    <MultiChart
      kind="line"
      data={chartData(rows, spec.x!, spec.y!)}
      x={spec.x!}
      lines={seriesStyles(spec.y!)}
      title={spec.title}
      legend
      endLabels
    />
  )
}
