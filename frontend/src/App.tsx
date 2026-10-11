import { useEffect, useRef } from 'react'
import styles from './App.module.css'
import { getHealth } from './api/client'
import { EntryCard } from './components/EntryCard'
import { ExampleChips } from './components/ExampleChips'
import { InputBar } from './components/InputBar'
import { EXAMPLE_QUESTIONS } from './config/examples'
import { useAsk } from './hooks/useAsk'
import { useSpeak } from './hooks/useSpeak'
import { useVoiceInput } from './hooks/useVoiceInput'

export default function App() {
  const speaker = useSpeak()
  const { entries, busy, submit, toggle, retry } = useAsk({
    onStart: speaker.stop,
    // Speech starts here, in parallel with drawing the answer (FR-ST-27).
    onAnswered: (id, result) => speaker.speak(id, result.answer, result.signature),
  })
  const voiceInput = useVoiceInput((question, timing) => submit(question, 'voice', timing))
  // The answer to a spoken question arrives long after the click, so audio is unlocked on the mic click.
  const voice = {
    ...voiceInput,
    toggle: () => {
      speaker.unlock()
      voiceInput.toggle()
    },
  }
  const newest = useRef<HTMLLIElement>(null)
  const newestId = entries.at(-1)?.id

  // Wakes the backend; the result is ignored (FR-FE-11).
  useEffect(() => {
    void getHealth()
  }, [])

  // Entries are capped at 20; the speaker forgets the audio of the ones that fell off.
  const { keepOnly } = speaker
  useEffect(() => {
    keepOnly(entries.map((entry) => entry.id))
  }, [entries, keepOnly])

  // Runs when a new entry starts, not when its answer arrives (FR-FE-72).
  useEffect(() => {
    if (newestId === undefined) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    newest.current?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' })
  }, [newestId])

  // Audio must be unlocked inside the user's click or key press, before anything is awaited (FR-FE-40).
  function ask(question: string) {
    speaker.unlock()
    voiceInput.clearError()
    submit(question, 'text')
  }

  // Retry sends a new request, so it unlocks audio in its click too.
  function retryQuestion(id: number) {
    speaker.unlock()
    retry(id)
  }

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
              onPick={ask}
            />
          </section>
        ) : (
          <ol className={styles.entries}>
            {entries.map((entry) => (
              <li key={entry.id} ref={entry.id === newestId ? newest : undefined}>
                <EntryCard
                  entry={entry}
                  onToggle={toggle}
                  onRetry={retryQuestion}
                  audio={speaker.audio[entry.id]}
                  onReplay={speaker.replay}
                  onStop={() => speaker.stop()}
                />
              </li>
            ))}
          </ol>
        )}
      </main>
      <div className={styles.pinned}>
        <InputBar busy={busy} voice={voice} onSubmit={ask} />
      </div>
    </div>
  )
}
