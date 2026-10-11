import { useState } from 'react'
import type { AskResponse } from '../api/types'
import styles from './DataTable.module.css'

const PREVIEW_ROWS = 10

type Cell = AskResponse['rows'][number][string]

const format = (cell: Cell) =>
  cell === null ? '—' : typeof cell === 'number' ? cell.toLocaleString('en-GB') : cell

/** The rows as a table: the first 10, then all of them on request (FR-FE-21). */
export function DataTable({ rows }: { rows: AskResponse['rows'] }) {
  const [showAll, setShowAll] = useState(false)
  if (rows.length === 0) return null
  const columns = Object.keys(rows[0])
  const shown = showAll ? rows : rows.slice(0, PREVIEW_ROWS)

  return (
    <div>
      {/* Wide tables scroll sideways inside the card; focusable so the keyboard can scroll it. */}
      <div className={styles.scroll} role="region" aria-label="Data" tabIndex={0}>
        <table className={styles.table}>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column} scope="col">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((row, i) => (
              <tr key={i}>
                {columns.map((column) => (
                  <td key={column}>{format(row[column])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!showAll && rows.length > PREVIEW_ROWS && (
        <button type="button" className="btn btn-secondary" onClick={() => setShowAll(true)}>
          Show all {rows.length} rows
        </button>
      )}
    </div>
  )
}
