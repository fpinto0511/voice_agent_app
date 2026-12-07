import type { AskResponse } from '../api/types'
import { MultiChart } from './MultiChart'
import { chartData, seriesStyles } from './chartData'

/** One bar group per x value, one bar per y column. `x` and `y` are present (ChartView checks). */
export function BarChartView({ rows, spec }: { rows: AskResponse['rows']; spec: AskResponse['chart_spec'] }) {
  const y = spec.y!
  return (
    <MultiChart
      kind="bar"
      data={chartData(rows, spec.x!, y)}
      x={spec.x!}
      lines={seriesStyles(y)}
      title={spec.title}
      legend={y.length > 1}
      endLabels={false}
      colourPerBar={y.length === 1}
    />
  )
}
