import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, XAxis, YAxis } from 'recharts'
import type { AskResponse } from '../api/types'
import styles from './Chart.module.css'
import { AXIS_TICK, ChartFrame, GRID_STROKE, legendLabel } from './ChartFrame'
import { pivotSeries, seriesLines, seriesValues, sharedDomain } from './chartData'
import { EndLabel } from './LineChartView'

type Spec = AskResponse['chart_spec']
type Line = ReturnType<typeof seriesLines>[number]

const PANEL_MIN_HEIGHT = 140 // FR-FE-26

/** The Recharts chart for one set of lines. Returned as an element: ResponsiveContainer needs the chart as its direct child. */
function plot(spec: Spec, data: ReturnType<typeof pivotSeries>, lines: Line[], opts: { domain?: [number, number]; legend: boolean; endLabels: boolean }) {
  const axes = [
    <CartesianGrid key="grid" stroke={GRID_STROKE} vertical={false} />,
    <XAxis key="x" dataKey={spec.x} tick={AXIS_TICK} stroke={GRID_STROKE} />,
    <YAxis key="y" tick={AXIS_TICK} stroke={GRID_STROKE} domain={opts.domain} />,
    opts.legend && <Legend key="legend" formatter={legendLabel} itemSorter={null} />,
  ]
  if (spec.type === 'bar') {
    return (
      <BarChart data={data} accessibilityLayer={false}>
        {axes}
        {lines.map((l) => (
          <Bar key={l.key} dataKey={l.key} name={l.name} fill={l.colour} isAnimationActive={false} />
        ))}
      </BarChart>
    )
  }
  return (
    <LineChart data={data} accessibilityLayer={false} margin={opts.endLabels ? { right: 110 } : undefined}>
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
          label={opts.endLabels ? <EndLabel last={data.length - 1} name={l.name} colour={l.colour} /> : undefined}
        />
      ))}
    </LineChart>
  )
}

/**
 * `series` splits long rows into lines or bars. Up to MAX_OVERLAID lines share one chart (colour = series value,
 * dash = y column); more become one panel per series value on a shared x and y range (FR-FE-26).
 */
export function SeriesChart({ rows, spec, layout }: { rows: AskResponse['rows']; spec: Spec; layout: 'overlaid' | 'panels' }) {
  const data = pivotSeries(rows, spec)
  const lines = seriesLines(rows, spec, layout)

  if (layout === 'overlaid') {
    return (
      <ChartFrame title={spec.title}>{plot(spec, data, lines, { legend: true, endLabels: true })}</ChartFrame>
    )
  }

  const domain = sharedDomain(rows, spec) // one y range, or a small player would look as big as a star
  return (
    <div className={styles.panels}>
      {seriesValues(rows, spec.series!).map((value, i) => (
        <figure key={value} className={styles.panel}>
          <figcaption className={`muted ${styles.panelTitle}`}>{value}</figcaption>
          <ChartFrame title={`${spec.title ?? 'Chart'}: ${value}`} minHeight={PANEL_MIN_HEIGHT} height={PANEL_MIN_HEIGHT + 20}>
            {plot(spec, data, lines.filter((l) => l.seriesIndex === i), { domain, legend: spec.y!.length > 1, endLabels: false })}
          </ChartFrame>
        </figure>
      ))}
    </div>
  )
}
