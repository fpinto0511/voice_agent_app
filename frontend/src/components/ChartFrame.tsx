import type { ReactElement } from 'react'
import { ResponsiveContainer } from 'recharts'
import styles from './Chart.module.css'

export const MIN_CHART_HEIGHT = 240 // FR-FE-75

// Axis text and grid share these so every chart looks the same (tokens only).
export const AXIS_TICK = { fill: 'var(--color-text-muted)', fontSize: 12 }
export const GRID_STROKE = 'var(--color-border)'

interface ChartFrameProps {
  title?: string
  children: ReactElement
  minHeight?: number // small-multiple panels are shorter than a full chart
  height?: number
}

/** Sizes a chart to its card and names it for screen readers; the exact values are behind "Show data". */
export function ChartFrame({ title, children, minHeight = MIN_CHART_HEIGHT, height }: ChartFrameProps) {
  return (
    <div role="img" aria-label={title ?? 'Chart'} className={styles.frame} style={{ minHeight, height }}>
      <ResponsiveContainer width="100%" height="100%">
        {children}
      </ResponsiveContainer>
    </div>
  )
}

/** Legend text in the muted colour; Recharts would otherwise paint it in the series colour. */
export const legendLabel = (name: string) => <span style={{ color: 'var(--color-text-muted)' }}>{name}</span>
