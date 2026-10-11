import { useId, useState } from 'react'
import type { AskResponse } from '../api/types'
import type { Entry } from '../hooks/entriesReducer'
import type { EntryAudio } from '../hooks/useSpeak'
import { formatSql } from '../formatSql'
import { formatTimings } from '../timings'
import { ChartView } from './ChartView'
import { DataTable } from './DataTable'
import styles from './EntryCard.module.css'

const STATUS_LABEL = { pending: 'Working', answered: 'Answered', failed: 'Failed' } as const

interface Props {
  entry: Entry
  onToggle: (id: number) => void
  onRetry: (id: number) => void
  audio?: EntryAudio // the voice of this entry; without onReplay the card has no voice controls
  onReplay?: (id: number) => void
  onStop?: (id: number) => void // Stop shows while the audio loads or plays (FR-FE-44)
}

/** One question as an accordion entry (FR-FE-30, FR-FE-31). The parent owns open/closed. */
export function EntryCard({ entry, onToggle, onRetry, audio, onReplay, onStop }: Props) {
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
        {!entry.open && <span className={`muted ${styles.preview}`}>{preview}</span>}
        <span className="eyebrow">{STATUS_LABEL[entry.status]}</span>
      </button>
      {entry.open && (
        <div id={bodyId} className={styles.body}>
          {/* One live region from pending to answered or failed, so a screen reader announces the change (NFR-FE-11). */}
          <div role="status" aria-live="polite">
            {entry.status === 'pending' && <p className="muted">{entry.statusLabel ?? 'Thinking...'}</p>}
            {entry.status === 'failed' && <p>{entry.errorMessage}</p>}
            {entry.status === 'answered' && entry.result && <p className={`serif ${styles.answer}`}>{entry.result.answer}</p>}
          </div>
          {entry.status === 'failed' && (
            <button type="button" className="btn" onClick={() => onRetry(entry.id)}>
              Retry
            </button>
          )}
          {entry.status === 'answered' && entry.result && (
            <AnsweredBody
              result={entry.result}
              audio={audio}
              onReplay={onReplay && (() => onReplay(entry.id))}
              onStop={onStop && (() => onStop(entry.id))}
              timings={formatTimings({
                heardMs: entry.heardMs,
                answeredMs: entry.totalMs,
                // The first playing event only: a replay does not change it (FR-FE-27).
                audioAfterMs:
                  audio?.playingAt !== undefined && entry.startedAt !== undefined
                    ? audio.playingAt - entry.startedAt
                    : undefined,
              })}
            />
          )}
        </div>
      )}
    </section>
  )
}

interface BodyProps {
  result: AskResponse
  audio?: EntryAudio
  onReplay?: () => void
  onStop?: () => void
  timings: string | null
}

function AnsweredBody({ result, audio, onReplay, onStop, timings }: BodyProps) {
  const [showSql, setShowSql] = useState(false)
  const [showData, setShowData] = useState(false)
  const refusal = result.status !== 'answered'
  // `table` entries already show their rows (FR-FE-25).
  const canShowData = ['bar', 'line', 'value'].includes(result.chart_spec.type)

  return (
    <>
      {onReplay && (
        <div className={styles.voice}>
          <button type="button" className="btn btn-secondary" disabled={audio?.state === 'loading'} onClick={onReplay}>
            Replay
          </button>
          {onStop && (audio?.state === 'loading' || audio?.state === 'playing') && (
            <button type="button" className="btn btn-secondary" aria-label="Stop audio" onClick={onStop}>
              Stop
            </button>
          )}
          {audio?.state === 'unavailable' && <span className="muted">Voice unavailable</span>}
        </div>
      )}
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
          {showSql && <pre className={styles.sql}>{formatSql(result.sql!)}</pre>}
          {showData && <DataTable rows={result.rows} />}
        </>
      )}
      {timings && <p className="muted">{timings}</p>}
    </>
  )
}
