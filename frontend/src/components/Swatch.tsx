import type { PlotLine } from './chartData'

/** The colour and dash of one line, or the fill of one bar group, for the legend and the tooltip rows. */
export function Swatch({ kind, line }: { kind: 'line' | 'bar'; line: PlotLine }) {
  return (
    <svg data-swatch width="24" height="10" aria-hidden="true" focusable="false" style={{ flex: 'none' }}>
      {kind === 'bar' ? (
        <rect width="24" height="10" rx="2" fill={line.colour} />
      ) : (
        <line x1="0" y1="5" x2="24" y2="5" stroke={line.colour} strokeWidth="2" strokeDasharray={line.dash} />
      )}
    </svg>
  )
}
