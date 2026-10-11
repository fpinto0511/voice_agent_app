import styles from './ExampleChips.module.css'

interface Props {
  questions: string[]
  disabled: boolean
  onPick: (question: string) => void
}

export function ExampleChips({ questions, disabled, onPick }: Props) {
  return (
    <ul className={styles.list} aria-label="Example questions">
      {questions.map((question) => (
        <li key={question}>
          <button type="button" className="chip" disabled={disabled} onClick={() => onPick(question)}>
            {question}
          </button>
        </li>
      ))}
    </ul>
  )
}
