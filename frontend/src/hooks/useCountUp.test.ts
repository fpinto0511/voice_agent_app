// useCountUp: counts from 0 to the target, or shows the target at once under reduced motion.
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useCountUp } from './useCountUp'

const reducedMotion = (reduced: boolean) =>
  (window.matchMedia = vi.fn(() => ({ matches: reduced })) as never)
const advance = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('useCountUp', () => {
  it('starts at 0, passes through smaller numbers and ends on the target', async () => {
    reducedMotion(false)
    const { result } = renderHook(() => useCountUp(50149, 1000))
    expect(result.current).toBe(0)
    await advance(500)
    expect(result.current).toBeGreaterThan(0)
    expect(result.current).toBeLessThan(50149)
    await advance(600)
    expect(result.current).toBe(50149)
  })

  it('never goes down while counting', async () => {
    reducedMotion(false)
    const { result } = renderHook(() => useCountUp(1000, 1000))
    let last = 0
    for (let i = 0; i < 12; i++) {
      await advance(100)
      expect(result.current).toBeGreaterThanOrEqual(last)
      last = result.current
    }
  })

  it('shows the target at once under reduced motion', () => {
    reducedMotion(true)
    const { result } = renderHook(() => useCountUp(88958, 1000))
    expect(result.current).toBe(88958)
  })

  it('shows the target at once when matchMedia is missing', () => {
    ;(window as { matchMedia?: unknown }).matchMedia = undefined
    const { result } = renderHook(() => useCountUp(175165, 1000))
    expect(result.current).toBe(175165)
  })
})
