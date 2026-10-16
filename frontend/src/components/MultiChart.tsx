import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, XAxis, YAxis } from 'recharts'
import { AXIS_TICK, ChartFrame, GRID_STROKE } from './ChartFrame'
import { chartTooltip } from './ChartTooltip'
import { EndLabel } from './EndLabel'
import { SeriesLegend } from './SeriesLegend'
import { chartHeight, type chartData, type PlotLine } from './chartData'

interface Props {
  kind: 'line' | 'bar'
  data: ReturnType<typeof chartData>
  x: string
  lines: PlotLine[]
  title?: string
  legend: boolean
  endLabels: boolean
  colourPerBar?: boolean // a plain one-column bar chart: each bar takes the next colour (no legend to explain them)
}

const DIMMED = 0.25 // opacity of the lines that are not the focused one
const CHART_COLOURS = 6 // --chart-1 .. --chart-6 in tokens.css

/** 200000000 -> "200M", so large values fit the y axis. */
const compact = (value: number) => new Intl.NumberFormat('en', { notation: 'compact' }).format(value)

/**
 * One line or bar chart with its legend. The legend hides and shows lines (a hidden line leaves the plot, the
 * tooltip and the y range, but keeps its colour); the focused line, from the legend or the plot, is drawn
 * heavier and the others dimmed. Both pieces of state live here, per chart.
 */
export function MultiChart({ kind, data, x, lines, title, legend, endLabels, colourPerBar }: Props) {
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set())
  const [focus, setFocus] = useState<string>()
  const visible = lines.filter((l) => !hidden.has(l.key))
  const focused = visible.some((l) => l.key === focus) ? focus : undefined // a hidden line cannot hold the focus

  const toggle = (key: string) =>
    setHidden((was) => {
      const now = new Set(was)
      if (!now.delete(key)) now.add(key)
      return now
    })
  const dimmed = (key: string) => focused !== undefined && focused !== key
  const pointer = (key: string) => ({ onMouseEnter: () => setFocus(key), onMouseLeave: () => setFocus(undefined) })

  // Bars show every name, tilted so they fit; lines keep Recharts' automatic thinning (dates, years).
  const xAxisProps = kind === 'bar' ? { interval: 0, angle: -35, textAnchor: 'end' as const, height: 80 } : {}
  const axes = [
    <CartesianGrid key="grid" stroke={GRID_STROKE} vertical={false} />,
    <XAxis key="x" dataKey={x} tick={AXIS_TICK} stroke={GRID_STROKE} {...xAxisProps} />,
    <YAxis key="y" tick={AXIS_TICK} stroke={GRID_STROKE} tickFormatter={compact} />,
    chartTooltip(kind, visible),
  ]

  return (
    <>
      <ChartFrame title={title} height={chartHeight(lines.length)}>
        {kind === 'bar' ? (
          <BarChart data={data} accessibilityLayer={false}>
            {axes}
            {visible.map((l) => (
              <Bar
                key={l.key}
                dataKey={l.key}
                name={l.name}
                fill={l.colour}
                fillOpacity={dimmed(l.key) ? DIMMED : 1}
                isAnimationActive={false}
                {...pointer(l.key)}
              >
                {colourPerBar &&
                  data.map((_, i) => <Cell key={i} fill={`var(--chart-${(i % CHART_COLOURS) + 1})`} />)}
              </Bar>
            ))}
          </BarChart>
        ) : (
          <LineChart data={data} accessibilityLayer={false} margin={endLabels ? { right: 110 } : undefined}>
            {axes}
            {visible.map((l) => (
              <Line
                key={l.key}
                dataKey={l.key}
                name={l.name}
                stroke={l.colour}
                strokeDasharray={l.dash}
                strokeWidth={focused === l.key ? 3 : dimmed(l.key) ? 1 : 2}
                strokeOpacity={dimmed(l.key) ? DIMMED : 1}
                dot={false}
                isAnimationActive={false}
                label={endLabels ? <EndLabel last={data.length - 1} name={l.name} colour={l.colour} /> : undefined}
                {...pointer(l.key)}
              />
            ))}
          </LineChart>
        )}
      </ChartFrame>
      {legend && <SeriesLegend kind={kind} lines={lines} hidden={hidden} onToggle={toggle} onFocus={setFocus} />}
    </>
  )
}
