import styles from './Chart.module.css'
import type { PlotLine } from './chartData'
import { Swatch } from './Swatch'

interface Props {
  kind: 'line' | 'bar'
  lines: PlotLine[]
  hidden: ReadonlySet<string>
  onToggle: (key: string) => void
  onFocus: (key: string | undefined) => void
}

/** One button per line: press it to hide or show that line; pointing at it or tabbing to it emphasises the line. */
export function SeriesLegend({ kind, lines, hidden, onToggle, onFocus }: Props) {
  return (
    <div role="group" aria-label="Legend" className={styles.legend}>
      {lines.map((line) => {
        const off = hidden.has(line.key)
        return (
          <button
            key={line.key}
            type="button"
            aria-pressed={!off}
            className={off ? `${styles.legendItem} ${styles.off}` : styles.legendItem}
            onClick={() => onToggle(line.key)}
            onMouseEnter={() => onFocus(line.key)}
            onMouseLeave={() => onFocus(undefined)}
            onFocus={() => onFocus(line.key)}
            onBlur={() => onFocus(undefined)}
          >
            <Swatch kind={kind} line={line} />
            {line.name}
          </button>
        )
      })}
    </div>
  )
}
