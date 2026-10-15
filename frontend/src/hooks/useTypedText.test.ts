// useTypedText: types each text out letter by letter, holds it, clears, and moves to the next.
import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TYPING, useTypedText } from './useTypedText'

const TEXTS = ['Who scored most?', 'Top transfers?']
const reducedMotion = (reduced: boolean) => (window.matchMedia = vi.fn(() => ({ matches: reduced })) as never)
const advance = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

beforeEach(() => {
  vi.useFakeTimers()
  reducedMotion(false)
})
afterEach(() => vi.useRealTimers())

describe('useTypedText', () => {
  it('is null when it is not active, so the caller shows its normal placeholder', () => {
    const { result } = renderHook(() => useTypedText(TEXTS, false))
    expect(result.current).toBeNull()
  })

  it('is null under reduced motion', () => {
    reducedMotion(true)
    const { result } = renderHook(() => useTypedText(TEXTS, true))
    expect(result.current).toBeNull()
  })

  it('is null when there are no texts', () => {
    const { result } = renderHook(() => useTypedText([], true))
    expect(result.current).toBeNull()
  })

  it('starts empty and types the first text one letter at a time', async () => {
    const { result } = renderHook(() => useTypedText(TEXTS, true))
    expect(result.current).toBe('')
    await advance(TYPING.gapMs + TYPING.charMs * 3)
    expect(result.current).toBe('Who')
    await advance(TYPING.charMs * 2)
    expect(result.current).toBe('Who s')
  })

  it('holds the whole text, then clears and types the next one', async () => {
    const { result } = renderHook(() => useTypedText(TEXTS, true))
    await advance(TYPING.gapMs + TYPING.charMs * TEXTS[0].length)
    expect(result.current).toBe(TEXTS[0])
    await advance(TYPING.holdMs - 1)
    expect(result.current).toBe(TEXTS[0])
    await advance(1)
    expect(result.current).toBe('')
    await advance(TYPING.gapMs + TYPING.charMs * 3)
    expect(result.current).toBe('Top')
  })

  it('wraps round to the first text after the last', async () => {
    const { result } = renderHook(() => useTypedText(TEXTS, true))
    const cycle = (text: string) => TYPING.gapMs + TYPING.charMs * text.length + TYPING.holdMs
    await advance(cycle(TEXTS[0]) + cycle(TEXTS[1]) + TYPING.gapMs + TYPING.charMs * 3)
    expect(result.current).toBe('Who')
  })

  it('stops and goes back to null when it becomes inactive', async () => {
    const { result, rerender } = renderHook(({ on }) => useTypedText(TEXTS, on), { initialProps: { on: true } })
    await advance(TYPING.gapMs + TYPING.charMs * 3)
    rerender({ on: false })
    expect(result.current).toBeNull()
    await advance(5000)
    expect(result.current).toBeNull()
  })
})
