import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, XAxis, YAxis } from 'recharts'
import type { AskResponse } from '../api/types'
import { AXIS_TICK, ChartFrame, GRID_STROKE, chartTooltip, legendLabel } from './ChartFrame'
import { pivotSeries, seriesLines } from './chartData'
import { EndLabel } from './LineChartView'

type Spec = AskResponse['chart_spec']

/** With more lines than this the end labels crowd each other; the legend and the tooltip name the lines instead. */
const MAX_END_LABELS = 6

/**
 * `series` splits long rows into lines or bars, all in one chart: colour = series value, dash = y column (or the
 * group of six series when there is one y column), so up to 12 lines stay apart (FR-FE-26).
 */
export function SeriesChart({ rows, spec }: { rows: AskResponse['rows']; spec: Spec }) {
  const data = pivotSeries(rows, spec)
  const lines = seriesLines(rows, spec)
  const axes = [
    <CartesianGrid key="grid" stroke={GRID_STROKE} vertical={false} />,
    <XAxis key="x" dataKey={spec.x} tick={AXIS_TICK} stroke={GRID_STROKE} />,
    <YAxis key="y" tick={AXIS_TICK} stroke={GRID_STROKE} />,
    <Legend key="legend" formatter={legendLabel} itemSorter={null} />,
    chartTooltip(spec.type === 'bar' ? 'bar' : 'line'),
  ]

  if (spec.type === 'bar') {
    return (
      <ChartFrame title={spec.title}>
        <BarChart data={data} accessibilityLayer={false}>
          {axes}
          {lines.map((l) => (
            <Bar key={l.key} dataKey={l.key} name={l.name} fill={l.colour} isAnimationActive={false} />
          ))}
        </BarChart>
      </ChartFrame>
    )
  }

  const endLabels = lines.length <= MAX_END_LABELS
  return (
    <ChartFrame title={spec.title}>
      <LineChart data={data} accessibilityLayer={false} margin={endLabels ? { right: 110 } : undefined}>
        {axes}
        {lines.map((l) => (
          <Line
            key={l.key}
            dataKey={l.key}
            name={l.name}
            stroke={l.colour}
            strokeDasharray={l.dash}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
            label={endLabels ? <EndLabel last={data.length - 1} name={l.name} colour={l.colour} /> : undefined}
          />
        ))}
      </LineChart>
    </ChartFrame>
  )
}
