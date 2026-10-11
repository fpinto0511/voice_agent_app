import { Bar, BarChart, CartesianGrid, Legend, XAxis, YAxis } from 'recharts'
import type { AskResponse } from '../api/types'
import { AXIS_TICK, ChartFrame, GRID_STROKE, chartTooltip, legendLabel } from './ChartFrame'
import { chartData, seriesStyles } from './chartData'

/** One bar group per x value, one bar per y column. `x` and `y` are present (ChartView checks). */
export function BarChartView({ rows, spec }: { rows: AskResponse['rows']; spec: AskResponse['chart_spec'] }) {
  const x = spec.x!
  const y = spec.y!
  return (
    <ChartFrame title={spec.title}>
      <BarChart data={chartData(rows, x, y)} accessibilityLayer={false}>
        <CartesianGrid stroke={GRID_STROKE} vertical={false} />
        <XAxis dataKey={x} tick={AXIS_TICK} stroke={GRID_STROKE} />
        <YAxis tick={AXIS_TICK} stroke={GRID_STROKE} />
        {y.length > 1 && <Legend formatter={legendLabel} />}
        {chartTooltip('bar')}
        {seriesStyles(y).map(({ key, colour }) => (
          <Bar key={key} dataKey={key} fill={colour} isAnimationActive={false} />
        ))}
      </BarChart>
    </ChartFrame>
  )
}
