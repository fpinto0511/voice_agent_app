import { useEffect, useRef } from 'react'
import styles from './App.module.css'
import { getHealth } from './api/client'
import { EntryCard } from './components/EntryCard'
import { ExampleChips } from './components/ExampleChips'
import { InputBar } from './components/InputBar'
import { EXAMPLE_QUESTIONS } from './config/examples'
import { useAsk } from './hooks/useAsk'
import { useVoiceInput } from './hooks/useVoiceInput'

export default function App() {
  const { entries, busy, submit, toggle, retry } = useAsk()
  const voice = useVoiceInput((question) => submit(question, 'voice'))
  const newest = useRef<HTMLLIElement>(null)
  const newestId = entries.at(-1)?.id

  // Wakes the backend; the result is ignored (FR-FE-11).
  useEffect(() => {
    void getHealth()
  }, [])

  // Runs when a new entry starts, not when its answer arrives (FR-FE-72).
  useEffect(() => {
    if (newestId === undefined) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    newest.current?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' })
  }, [newestId])

  return (
    <div className={styles.page}>
      <main className={styles.column}>
        {entries.length === 0 ? (
          <section className={styles.empty}>
            <h1 className={`serif ${styles.title}`}>Talk to your data</h1>
            <p className="muted" data-testid="tagline">
              Ask a question about football data and get a spoken answer with a chart.
            </p>
            <ExampleChips
              questions={EXAMPLE_QUESTIONS}
              disabled={busy || voice.state !== 'idle'}
              onPick={(question) => submit(question, 'text')}
            />
          </section>
        ) : (
          <ol className={styles.entries}>
            {entries.map((entry) => (
              <li key={entry.id} ref={entry.id === newestId ? newest : undefined}>
                <EntryCard entry={entry} onToggle={toggle} onRetry={retry} />
              </li>
            ))}
          </ol>
        )}
      </main>
      <div className={styles.pinned}>
        <InputBar busy={busy} voice={voice} onSubmit={(question) => submit(question, 'text')} />
      </div>
    </div>
  )
}
