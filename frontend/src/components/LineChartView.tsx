import { CartesianGrid, Legend, Line, LineChart, XAxis, YAxis } from 'recharts'
import type { AskResponse } from '../api/types'
import { AXIS_TICK, ChartFrame, GRID_STROKE, chartTooltip, legendLabel } from './ChartFrame'
import { chartData, seriesStyles } from './chartData'

interface EndLabelProps {
  x?: number
  y?: number
  index?: number
  last: number
  name: string
  colour: string
}

/** Recharts calls this for every point; only the last one gets the line's name. */
export function EndLabel({ x = 0, y = 0, index, last, name, colour }: EndLabelProps) {
  if (index !== last) return null
  return (
    <text className="line-end-label" x={x + 8} y={y} dy={4} fill={colour} fontSize={12}>
      {name}
    </text>
  )
}

/** One line per y column, each ending in its name so colour is not the only cue. */
export function LineChartView({ rows, spec }: { rows: AskResponse['rows']; spec: AskResponse['chart_spec'] }) {
  const x = spec.x!
  const y = spec.y!
  return (
    <ChartFrame title={spec.title}>
      <LineChart data={chartData(rows, x, y)} accessibilityLayer={false} margin={{ right: 72 }}>
        <CartesianGrid stroke={GRID_STROKE} vertical={false} />
        <XAxis dataKey={x} tick={AXIS_TICK} stroke={GRID_STROKE} />
        <YAxis tick={AXIS_TICK} stroke={GRID_STROKE} />
        <Legend formatter={legendLabel} />
        {chartTooltip('line')}
        {seriesStyles(y).map(({ key, colour, dash }) => (
          <Line
            key={key}
            dataKey={key}
            stroke={colour}
            strokeDasharray={dash}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
            label={<EndLabel last={rows.length - 1} name={key} colour={colour} />}
          />
        ))}
      </LineChart>
    </ChartFrame>
  )
}
