import type { AskResponse } from '../api/types'
import styles from './Chart.module.css'
import { DataTable } from './DataTable'
import { singleNumber } from './chartData'
import { formatCell } from './formatCell'

/** The one number, large, with the title as its label. Anything else is shown as a table. */
export function ValueTile({ rows, spec }: { rows: AskResponse['rows']; spec: AskResponse['chart_spec'] }) {
  const value = singleNumber(rows, spec.y?.[0] ?? '')
  if (value === null) return <DataTable rows={rows} />
  return (
    <div className={`card card-cream ${styles.tile}`}>
      <p className={`serif ${styles.number}`}>{formatCell(value)}</p>
      <p className={styles.label}>{spec.title}</p>
    </div>
  )
}
