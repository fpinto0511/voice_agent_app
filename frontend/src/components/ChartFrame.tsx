import type { ReactElement } from 'react'
import { ResponsiveContainer, Tooltip } from 'recharts'
import type { AskResponse } from '../api/types'
import styles from './Chart.module.css'
import { formatCell } from './formatCell'

export const MIN_CHART_HEIGHT = 240 // FR-FE-75

// Axis text and grid share these so every chart looks the same (tokens only).
export const AXIS_TICK = { fill: 'var(--color-text-muted)', fontSize: 12 }
export const GRID_STROKE = 'var(--color-border)'

interface ChartFrameProps {
  title?: string
  children: ReactElement
}

/** Sizes a chart to its card and names it for screen readers; the exact values are behind "Show data". */
export function ChartFrame({ title, children }: ChartFrameProps) {
  return (
    <div role="img" aria-label={title ?? 'Chart'} className={styles.frame} style={{ minHeight: MIN_CHART_HEIGHT }}>
      <ResponsiveContainer width="100%" height="100%">
        {children}
      </ResponsiveContainer>
    </div>
  )
}

/**
 * What shows on hover: the x label, then one row per series with its value, in the card colours. Recharts would
 * paint each row in its series colour, which is too dark for some of the six on this surface.
 * Returned as an element, like the chart itself, because Recharts reads its children directly.
 */
export const chartTooltip = (kind: 'bar' | 'line') => (
  <Tooltip
    isAnimationActive={false}
    formatter={(value) => formatCell(value as AskResponse['rows'][number][string])}
    contentStyle={{ background: 'var(--color-surface-2)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-sm)' }}
    labelStyle={{ color: 'var(--color-text)' }}
    itemStyle={{ color: 'var(--color-text)' }}
    cursor={kind === 'bar' ? { fill: 'var(--color-surface-2)', opacity: 0.6 } : { stroke: 'var(--color-border)' }}
  />
)

/** Legend text in the muted colour; Recharts would otherwise paint it in the series colour. */
export const legendLabel = (name: string) => <span style={{ color: 'var(--color-text-muted)' }}>{name}</span>
