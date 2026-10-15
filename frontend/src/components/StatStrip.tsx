import stats from '../config/datasetStats.json'
import { useCountUp } from '../hooks/useCountUp'
import styles from './StatStrip.module.css'

const COUNT_MS = 1600
const LABELS = ['players', 'games', 'goals', 'transfers'] as const
const format = (n: number) => n.toLocaleString('en-GB')

function Stat({ name }: { name: (typeof LABELS)[number] }) {
  const value = useCountUp(stats[name], COUNT_MS)
  // data-final reserves the width of the final number, so the line does not shift while counting.
  return (
    <span>
      <span className={styles.number} data-final={format(stats[name])}>
        {format(value)}
      </span>{' '}
      {name}
    </span>
  )
}

// Shows how much data is behind the answers. Screen readers get the final numbers once, not the count.
export function StatStrip() {
  return (
    <p className="muted">
      <span data-testid="stats-visual" aria-hidden="true" className={styles.strip}>
        {LABELS.map((name) => (
          <Stat key={name} name={name} />
        ))}
      </span>
      <span className="sr-only" data-testid="stats-text">
        Built on {LABELS.map((name) => `${format(stats[name])} ${name}`).join(', ')}.
      </span>
    </p>
  )
}
