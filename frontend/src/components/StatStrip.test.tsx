import { render, screen } from '@testing-library/react'
import { act } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import stats from '../config/datasetStats.json'
import { StatStrip } from './StatStrip'

beforeEach(() => {
  vi.useFakeTimers()
  window.matchMedia = vi.fn(() => ({ matches: false })) as never
})
afterEach(() => vi.useRealTimers())

describe('StatStrip', () => {
  it('gives screen readers the final numbers at once, not the counting ones', () => {
    render(<StatStrip />)
    const text = screen.getByTestId('stats-text').textContent ?? ''
    expect(text).toContain(`${stats.players.toLocaleString('en-GB')} players`)
    expect(text).toContain(`${stats.games.toLocaleString('en-GB')} games`)
    expect(text).toContain(`${stats.goals.toLocaleString('en-GB')} goals`)
    expect(text).toContain(`${stats.transfers.toLocaleString('en-GB')} transfers`)
  })

  it('hides the counting numbers from assistive technology', () => {
    render(<StatStrip />)
    expect(screen.getByTestId('stats-visual')).toHaveAttribute('aria-hidden', 'true')
  })

  it('counts up to the real numbers', async () => {
    render(<StatStrip />)
    const visual = screen.getByTestId('stats-visual')
    expect(visual.textContent).toContain('0 players')
    await act(async () => void (await vi.advanceTimersByTimeAsync(3000)))
    expect(visual.textContent).toContain(`${stats.players.toLocaleString('en-GB')} players`)
  })
})
