import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTypedText } from '../hooks/useTypedText'
import type { VoiceInput } from '../hooks/useVoiceInput'
import styles from './InputBar.module.css'
import { MicButton } from './MicButton'

export const MAX_QUESTION_LENGTH = 300
const COUNTER_FROM = 250
const MIC_BLOCKED = 'Microphone blocked: type your question instead'
const STATUS_LINES = { recording: 'Listening...', transcribing: 'Transcribing...' } as const

interface Props {
  busy: boolean
  voice: VoiceInput
  onSubmit: (question: string) => void
  /** Example questions typed out over the empty box (landing page only). */
  suggestions?: string[]
}

export function InputBar({ busy, voice, onSubmit, suggestions }: Props) {
  const [text, setText] = useState('')
  const [focused, setFocused] = useState(false)
  const field = useRef<HTMLInputElement>(null)
  const question = text.trim()
  // Typing is off while a question runs and while the mic is in use. The box is read-only, not
  // disabled: a disabled box drops keyboard focus to <body>.
  const locked = busy || voice.state !== 'idle'
  // Drawn over the empty box; the real placeholder stays in the DOM for assistive technology and tests.
  const typed = useTypedText(suggestions ?? [], text === '' && !locked && !focused)
  // The mic keeps focus while it is only busy (aria-disabled); only a blocked mic is truly disabled.
  const micBusy = busy || voice.state === 'requesting' || voice.state === 'transcribing'

  // The one allowed focus move (NFR-FE-11): a blocked mic sends the user to the text box.
  useEffect(() => {
    if (voice.blocked) field.current?.focus()
  }, [voice.blocked])

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!question || locked) return
    onSubmit(question)
    setText('')
  }

  return (
    <form className={styles.bar} onSubmit={handleSubmit}>
      <p className={`muted ${styles.status}`} role="status" aria-live="polite">
        {voice.state === 'recording' || voice.state === 'transcribing' ? STATUS_LINES[voice.state] : ''}
      </p>
      {voice.error && (
        <p className={`muted ${styles.status}`} role="alert">
          {voice.error}
        </p>
      )}
      {voice.blocked && (
        <p id="mic-blocked" className={`muted ${styles.status}`}>
          {MIC_BLOCKED}
        </p>
      )}
      <div className={styles.row}>
        <MicButton
          state={voice.state}
          secondsLeft={voice.secondsLeft}
          disabled={voice.blocked}
          busy={micBusy}
          describedBy={voice.blocked ? 'mic-blocked' : undefined}
          onClick={voice.toggle}
        />
        <div className={styles.field}>
          <input
            ref={field}
            type="text"
            className="input"
            aria-label="Your question"
            placeholder="Ask a new question about football data"
            data-typing={typed !== null || undefined}
            maxLength={MAX_QUESTION_LENGTH}
            value={text}
            readOnly={locked}
            aria-disabled={locked || undefined}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            onChange={(event) => {
              voice.clearError()
              setText(event.target.value)
            }}
          />
          {typed !== null && (
            <span className={styles.typed} data-testid="typed-placeholder" aria-hidden="true">
              {typed}
            </span>
          )}
        </div>
        {/* aria-disabled, not disabled: the button keeps keyboard focus after Enter on it. handleSubmit does the guarding. */}
        <button type="submit" className="btn" aria-disabled={!question || locked || undefined}>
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
