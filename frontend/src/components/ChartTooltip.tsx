import { Tooltip, type TooltipContentProps } from 'recharts'
import type { AskResponse } from '../api/types'
import type { PlotLine } from './chartData'
import { formatCell } from './formatCell'
import { Swatch } from './Swatch'

type Cell = AskResponse['rows'][number][string]

// Card tokens: Recharts would paint a white box and each row in its series colour, too dark for some of the six.
const BOX = {
  background: 'var(--color-surface-2)',
  border: '1px solid var(--color-border)',
  borderRadius: 'var(--radius-sm)',
  color: 'var(--color-text)',
  padding: 'var(--space-2) var(--space-3)',
  fontSize: 'var(--text-sm)',
}
const ROW = { display: 'flex', alignItems: 'center', gap: 'var(--space-2)', marginTop: 'var(--space-1)' }

interface BodyProps extends TooltipContentProps {
  kind: 'line' | 'bar'
  lines: PlotLine[]
}

/** The x label, then one row per line still showing: its swatch, name and value. */
function TooltipBody({ active, payload, label, kind, lines }: BodyProps) {
  if (!active || !payload?.length) return null
  return (
    <div data-tooltip style={BOX}>
      <div>{label}</div>
      {payload.map((entry) => {
        const line = lines.find((l) => l.key === entry.dataKey)
        if (!line) return null
        return (
          <div key={line.key} data-tooltip-row style={ROW}>
            <Swatch kind={kind} line={line} />
            <span>
              {line.name}: {formatCell(entry.value as Cell)}
            </span>
          </div>
        )
      })}
    </div>
  )
}

/** Returned as an element, like the chart itself, because Recharts reads its children directly. */
export const chartTooltip = (kind: 'line' | 'bar', lines: PlotLine[]) => (
  <Tooltip
    isAnimationActive={false}
    cursor={kind === 'bar' ? { fill: 'var(--color-surface-2)', opacity: 0.6 } : { stroke: 'var(--color-border)' }}
    content={(props) => <TooltipBody {...props} kind={kind} lines={lines} />}
  />
)
