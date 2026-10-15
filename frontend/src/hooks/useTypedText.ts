import { useEffect, useState } from 'react'
import { prefersReducedMotion } from '../motion'

export const TYPING = { charMs: 55, holdMs: 1800, gapMs: 400 }

// Types each text out one letter at a time, holds it, clears, and goes on to the next, round and round.
// Returns null when it is not running, so the caller shows its normal placeholder.
export function useTypedText(texts: string[], active: boolean): string | null {
  const [shown, setShown] = useState('')
  const running = active && texts.length > 0 && !prefersReducedMotion()

  useEffect(() => {
    if (!running) return
    let index = 0
    let typedLetters = 0
    let timer: ReturnType<typeof setTimeout>

    function tick() {
      const text = texts[index]
      if (typedLetters < text.length) {
        typedLetters += 1
        setShown(text.slice(0, typedLetters))
        timer = setTimeout(tick, typedLetters < text.length ? TYPING.charMs : TYPING.holdMs)
      } else {
        typedLetters = 0
        index = (index + 1) % texts.length
        setShown('')
        timer = setTimeout(tick, TYPING.gapMs + TYPING.charMs)
      }
    }

    setShown('')
    timer = setTimeout(tick, TYPING.gapMs + TYPING.charMs)
    return () => clearTimeout(timer)
  }, [texts, running])

  return running ? shown : null
}
