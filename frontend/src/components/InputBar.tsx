import { useState, type FormEvent } from 'react'
import styles from './InputBar.module.css'

export const MAX_QUESTION_LENGTH = 300
const COUNTER_FROM = 250

interface Props {
  busy: boolean
  onSubmit: (question: string) => void
}

export function InputBar({ busy, onSubmit }: Props) {
  const [text, setText] = useState('')
  const question = text.trim()

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!question || busy) return
    onSubmit(question)
    setText('')
  }

  return (
    <form className={styles.bar} onSubmit={handleSubmit}>
      <div className={styles.row}>
        <input
          type="text"
          className={`input ${styles.field}`}
          aria-label="Your question"
          placeholder="Ask a new question about football data"
          maxLength={MAX_QUESTION_LENGTH}
          value={text}
          disabled={busy}
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" className="btn" disabled={!question || busy}>
          Ask
        </button>
      </div>
      {text.length >= COUNTER_FROM && (
        <p className={`muted ${styles.counter}`}>
          {text.length} / {MAX_QUESTION_LENGTH}
        </p>
      )}
    </form>
  )
}
