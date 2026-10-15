import styles from './PitchLines.module.css'

// A football pitch (105 x 68 m, drawn at 10 units a metre with a 40 unit margin), behind the page.
// delay: seconds before the line starts drawing itself.
const LINES = [
  { d: 'M40 40 H1010 V640 H40 V40', delay: 0 }, // outline
  { d: 'M525 40 V640', delay: 0.4 }, // halfway line
  { d: 'M433.5 340 a91.5 91.5 0 1 0 183 0 a91.5 91.5 0 1 0 -183 0', delay: 0.8 }, // centre circle
  { d: 'M40 138 H206 V542 H40', delay: 1.2 }, // left penalty box
  { d: 'M40 238 H100 V442 H40', delay: 1.3 }, // left goal box
  { d: 'M1010 138 H844 V542 H1010', delay: 1.4 }, // right penalty box
  { d: 'M1010 238 H950 V442 H1010', delay: 1.5 }, // right goal box
]

// Decorative. The lines draw themselves once and stay. Under reduced motion the global rule stops the
// animation and the pitch is simply there.
export function PitchLines() {
  return (
    <svg
      className={styles.pitch}
      data-testid="pitch"
      aria-hidden="true"
      viewBox="0 0 1050 680"
      preserveAspectRatio="xMidYMid meet"
    >
      {LINES.map(({ d, delay }) => (
        <path
          key={d}
          d={d}
          data-line
          pathLength="1"
          className={styles.line}
          style={{ animationDelay: `${delay}s` }}
        />
      ))}
    </svg>
  )
}
