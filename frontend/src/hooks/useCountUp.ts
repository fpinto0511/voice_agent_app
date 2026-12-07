import { useEffect, useState } from 'react'
import { prefersReducedMotion } from '../motion'

const STEP_MS = 40

// Counts from 0 to `target` over `durationMs`, easing out. Under reduced motion it is the target at once.
export function useCountUp(target: number, durationMs: number) {
  const reduced = prefersReducedMotion()
  const [value, setValue] = useState(0)

  useEffect(() => {
    if (reduced) return
    const started = Date.now()
    const timer = setInterval(() => {
      const done = Math.min((Date.now() - started) / durationMs, 1)
      setValue(Math.round(target * (1 - (1 - done) ** 3)))
      if (done === 1) clearInterval(timer)
    }, STEP_MS)
    return () => clearInterval(timer)
  }, [target, durationMs, reduced])

  return reduced ? target : value
}
