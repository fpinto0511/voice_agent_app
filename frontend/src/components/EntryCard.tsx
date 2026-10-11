import { useId, useState } from 'react'
import type { AskResponse } from '../api/types'
import type { Entry } from '../hooks/entriesReducer'
import { ChartView } from './ChartView'
import { DataTable } from './DataTable'
import styles from './EntryCard.module.css'

const STATUS_LABEL = { pending: 'Working', answered: 'Answered', failed: 'Failed' } as const

interface Props {
  entry: Entry
  onToggle: (id: number) => void
  onRetry: (id: number) => void
}

/** One question as an accordion entry (FR-FE-30, FR-FE-31). The parent owns open/closed. */
export function EntryCard({ entry, onToggle, onRetry }: Props) {
  const bodyId = useId()
  const preview =
    entry.status === 'answered' ? entry.result?.answer : entry.status === 'failed' ? entry.errorMessage : entry.statusLabel ?? 'Thinking...'

  return (
    <section className={`card ${styles.entry}`}>
      <button
        type="button"
        className={styles.header}
        aria-expanded={entry.open}
        aria-controls={bodyId}
        onClick={() => onToggle(entry.id)}
      >
        <span className={styles.question}>{entry.source === 'voice' ? `You asked: ${entry.question}` : entry.question}</span>
        <span className={`muted ${styles.preview}`}>{preview}</span>
        <span className="eyebrow">{STATUS_LABEL[entry.status]}</span>
      </button>
      {entry.open && (
        <div id={bodyId} className={styles.body}>
          {entry.status === 'pending' && (
            <p className="muted" role="status" aria-live="polite">
              {entry.statusLabel ?? 'Thinking...'}
            </p>
          )}
          {entry.status === 'failed' && (
            <>
              <p>{entry.errorMessage}</p>
              <button type="button" className="btn" onClick={() => onRetry(entry.id)}>
                Retry
              </button>
            </>
          )}
          {entry.status === 'answered' && entry.result && <AnsweredBody result={entry.result} />}
        </div>
      )}
    </section>
  )
}

function AnsweredBody({ result }: { result: AskResponse }) {
  const [showSql, setShowSql] = useState(false)
  const [showData, setShowData] = useState(false)
  const refusal = result.status !== 'answered'
  // `table` entries already show their rows (FR-FE-25).
  const canShowData = ['bar', 'line', 'value'].includes(result.chart_spec.type)

  return (
    <>
      <p className={`serif ${styles.answer}`}>{result.answer}</p>
      {!refusal && (
        <>
          <ChartView result={result} />
          {result.truncated && <p className="muted">Showing the first 1,000 rows</p>}
          <div className={styles.toggles}>
            {result.sql && (
              <button type="button" className="btn btn-secondary" aria-expanded={showSql} onClick={() => setShowSql(!showSql)}>
                Show SQL
              </button>
            )}
            {canShowData && (
              <button type="button" className="btn btn-secondary" aria-expanded={showData} onClick={() => setShowData(!showData)}>
                Show data
              </button>
            )}
          </div>
          {showSql && <pre className={styles.sql}>{result.sql}</pre>}
          {showData && <DataTable rows={result.rows} />}
        </>
      )}
    </>
  )
}
