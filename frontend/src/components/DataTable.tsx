import type { AskResponse } from '../api/types'
import styles from './DataTable.module.css'
import { formatCell } from './formatCell'
import { humaniseColumn } from './humaniseColumn'

type Rows = AskResponse['rows']

/** A column is numeric when it has numbers and nothing but numbers or nulls: those line up on the right. */
const isNumeric = (rows: Rows, column: string) => {
  const cells = rows.map((row) => row[column]).filter((cell) => cell !== null)
  return cells.length > 0 && cells.every((cell) => typeof cell === 'number')
}

/** All the rows, ten of them tall; the rest scroll inside the table under a header that stays put (FR-FE-21). */
export function DataTable({ rows }: { rows: Rows }) {
  if (rows.length === 0) return null
  const columns = Object.keys(rows[0])
  const numeric = new Set(columns.filter((column) => isNumeric(rows, column)))
  const align = (column: string) => (numeric.has(column) ? { 'data-numeric': true } : {})

  return (
    // Focusable so the keyboard can scroll it, sideways as well as down.
    <div className={styles.scroll} role="region" aria-label="Data" tabIndex={0}>
      <table className={styles.table}>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col" {...align(column)}>
                {humaniseColumn(column)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map((column) => (
                <td key={column} {...align(column)}>
                  {formatCell(row[column])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
