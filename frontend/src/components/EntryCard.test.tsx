import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { axe } from 'jest-axe'
import { describe, expect, it, vi } from 'vitest'
import { ApiError, userMessage } from '../api/errors'
import type { AskResponse } from '../api/types'
import { fixtures, type FixtureName } from '../fixtures'
import type { Entry } from '../hooks/entriesReducer'
import type { EntryAudio } from '../hooks/useSpeak'
import { EntryCard } from './EntryCard'

const entryFor = (name: FixtureName, overrides: Partial<Entry> = {}): Entry => ({
  id: 1,
  question: `Question for ${name}`,
  source: 'text',
  status: 'answered',
  result: fixtures[name],
  open: true,
  ...overrides,
})

const failedEntry = (errorMessage: string, id = 3): Entry => ({
  id,
  question: 'Who scored most?',
  source: 'text',
  status: 'failed',
  errorMessage,
  open: true,
})

function setup(entry: Entry) {
  const onToggle = vi.fn()
  const onRetry = vi.fn()
  const view = render(<EntryCard entry={entry} onToggle={onToggle} onRetry={onRetry} />)
  return { onToggle, onRetry, ...view }
}

describe('EntryCard accordion', () => {
  it('collapsed: shows question, preview and status but not the body', () => {
    setup(entryFor('table', { open: false }))
    const header = screen.getByRole('button', { name: /Question for table/ })
    expect(header).toHaveAttribute('aria-expanded', 'false')
    expect(header).toHaveTextContent(fixtures.table.answer)
    expect(header).toHaveTextContent('Answered')
    expect(screen.queryByRole('button', { name: 'Show SQL' })).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('open: the header preview is hidden, the body carries the text', () => {
    setup(entryFor('table'))
    expect(screen.getByRole('button', { name: /Question for table/ })).not.toHaveTextContent(fixtures.table.answer)
  })

  it('open: aria-expanded is true and a header click asks to toggle this entry', async () => {
    const { onToggle } = setup(entryFor('table', { id: 7 }))
    const header = screen.getByRole('button', { name: /Question for table/ })
    expect(header).toHaveAttribute('aria-expanded', 'true')
    await userEvent.click(header)
    expect(onToggle).toHaveBeenCalledExactlyOnceWith(7)
  })

  it('each entry has its own state', () => {
    const noop = vi.fn()
    render(
      <>
        <EntryCard entry={entryFor('table', { id: 1, open: false })} onToggle={noop} onRetry={noop} />
        <EntryCard entry={entryFor('value', { id: 2, open: true })} onToggle={noop} onRetry={noop} />
      </>,
    )
    const headers = screen.getAllByRole('button', { name: /Question for/ })
    expect(headers[0]).toHaveAttribute('aria-expanded', 'false')
    expect(headers[1]).toHaveAttribute('aria-expanded', 'true')
  })
})

describe('EntryCard answered body', () => {
  it('shows the answer sentence once: the header preview only appears when collapsed', () => {
    setup(entryFor('value'))
    expect(screen.getAllByText(fixtures.value.answer)).toHaveLength(1)
  })

  it('Show SQL: hidden by default, click shows the sql with one clause per line', async () => {
    const sql = 'SELECT season, goals FROM player_goals WHERE player = 1 ORDER BY season LIMIT 10'
    setup(entryFor('bar', { result: { ...fixtures.bar, sql } }))
    expect(screen.queryByText(/SELECT/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show SQL' }))
    const lines = screen.getByText(/SELECT/).textContent!.split('\n')
    for (const clause of ['SELECT', 'FROM', 'WHERE', 'ORDER BY', 'LIMIT']) {
      expect(lines.some((line) => line.trimStart().startsWith(clause))).toBe(true)
    }
  })

  it.each(['no-answer', 'off-topic'] as const)('%s has no Show SQL, no Show data and no table', (name) => {
    setup(entryFor(name))
    expect(screen.queryByRole('button', { name: 'Show SQL' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Show data' })).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.getAllByText(fixtures[name].answer).length).toBeGreaterThan(0)
  })

  it('Show data: absent for the table fixture', () => {
    setup(entryFor('table'))
    expect(screen.queryByRole('button', { name: 'Show data' })).not.toBeInTheDocument()
  })

  it.each(['bar', 'line-two-y', 'value'] as const)('Show data: %s shows its rows on click', async (name) => {
    setup(entryFor(name))
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show data' }))
    const table = screen.getByRole('table')
    expect(within(table).getAllByRole('row')).toHaveLength(fixtures[name].rows.length + 1)
  })

  it('table fixture with 25 rows has all 25 in a scroll region and no Show all button', () => {
    setup(entryFor('table'))
    expect(screen.getAllByRole('row')).toHaveLength(26)
    expect(screen.getByRole('region', { name: 'Data' })).toHaveAttribute('tabindex', '0')
    expect(screen.queryByRole('button', { name: /Show all/ })).not.toBeInTheDocument()
  })

  it('truncated shows the note and not-truncated does not', () => {
    const { unmount } = setup(entryFor('table-truncated'))
    expect(screen.getByText('Showing the first 1,000 rows')).toBeInTheDocument()
    unmount()
    setup(entryFor('table'))
    expect(screen.queryByText('Showing the first 1,000 rows')).not.toBeInTheDocument()
  })

  it('an unknown chart type renders the table without throwing', () => {
    const pie = { ...fixtures.table, chart_spec: { type: 'pie' } } as unknown as AskResponse
    setup(entryFor('table', { result: pie }))
    expect(screen.getByRole('table')).toBeInTheDocument()
  })
})

describe('EntryCard failed and pending', () => {
  it('shows the message and Retry calls retry once with the id', async () => {
    const { onRetry } = setup(failedEntry(userMessage(new ApiError('rate_limited', ''))))
    expect(screen.getAllByText("You're asking too fast. Wait a minute and try again.")).toHaveLength(1) // the body; the preview is for collapsed cards
    expect(screen.getByRole('button', { name: /Who scored most/ })).toHaveTextContent('Failed')
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(onRetry).toHaveBeenCalledExactlyOnceWith(3)
  })

  it('an unknown error code shows the generic text and not the code', () => {
    setup(failedEntry(userMessage(new ApiError('weird_code', 'stack trace here'))))
    expect(screen.getAllByText('Something went wrong. Try again.').length).toBeGreaterThan(0)
    expect(screen.queryByText(/weird_code|stack trace/)).not.toBeInTheDocument()
  })

  it('pending shows "Thinking..." in a polite live region', () => {
    setup({ id: 4, question: 'Q?', source: 'text', status: 'pending', open: true })
    const status = screen.getByRole('status')
    expect(status).toHaveTextContent('Thinking...')
    expect(status).toHaveAttribute('aria-live', 'polite')
  })

  it('pending shows the stage label from the stream instead of "Thinking..."', () => {
    setup({ id: 4, question: 'Q?', source: 'text', status: 'pending', open: true, statusLabel: 'Running the query...' })
    expect(screen.getAllByText('Running the query...')).toHaveLength(1)
    expect(screen.getByRole('status')).toHaveTextContent('Running the query...')
    expect(screen.queryByText('Thinking...')).not.toBeInTheDocument()
  })
})

describe('EntryCard voice', () => {
  function setupVoice(entry: Entry, audio?: EntryAudio) {
    const onReplay = vi.fn()
    render(<EntryCard entry={entry} onToggle={vi.fn()} onRetry={vi.fn()} audio={audio} onReplay={onReplay} />)
    return { onReplay }
  }

  it('an answered entry has a Replay button that calls onReplay with its id', async () => {
    const { onReplay } = setupVoice(entryFor('bar', { id: 9 }), { state: 'idle' })
    await userEvent.click(screen.getByRole('button', { name: 'Replay' }))
    expect(onReplay).toHaveBeenCalledExactlyOnceWith(9)
    expect(screen.queryByText('Voice unavailable')).not.toBeInTheDocument()
  })

  it('a refusal can be replayed too', () => {
    setupVoice(entryFor('no-answer'), { state: 'idle' })
    expect(screen.getByRole('button', { name: 'Replay' })).toBeInTheDocument()
  })

  it('unavailable voice: the text, the chart and the Answered status stay, with a message and Replay', () => {
    setupVoice(entryFor('bar'), { state: 'unavailable' })
    expect(screen.getByText('Voice unavailable')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Replay' })).toBeEnabled()
    expect(screen.getByRole('button', { name: /Question for bar/ })).toHaveTextContent('Answered')
    expect(screen.getAllByText(fixtures.bar.answer).length).toBeGreaterThan(0)
  })

  describe('Stop', () => {
    function setupStop(audio: EntryAudio) {
      const onStop = vi.fn()
      render(
        <EntryCard entry={entryFor('bar', { id: 5 })} onToggle={vi.fn()} onRetry={vi.fn()} audio={audio} onReplay={vi.fn()} onStop={onStop} />,
      )
      return { onStop }
    }

    it.each<EntryAudio['state']>(['loading', 'playing'])('replaces Replay while the audio is %s', (state) => {
      setupStop({ state })
      expect(screen.getByRole('button', { name: 'Stop audio' })).toBeEnabled()
      expect(screen.queryByRole('button', { name: 'Replay' })).not.toBeInTheDocument()
    })

    it.each<EntryAudio['state']>(['idle', 'unavailable'])('is not shown when the audio is %s', (state) => {
      setupStop({ state })
      expect(screen.queryByRole('button', { name: 'Stop audio' })).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Replay' })).toBeInTheDocument()
    })

    it('is the same element as Replay, so keyboard focus survives the swap', () => {
      const entry = entryFor('bar', { id: 5 })
      const props = { entry, onToggle: vi.fn(), onRetry: vi.fn(), onReplay: vi.fn(), onStop: vi.fn() }
      const { rerender } = render(<EntryCard {...props} audio={{ state: 'playing' }} />)
      const button = screen.getByRole('button', { name: 'Stop audio' })
      button.focus()
      rerender(<EntryCard {...props} audio={{ state: 'idle' }} />)
      expect(screen.getByRole('button', { name: 'Replay' })).toBe(button)
      expect(button).toHaveFocus()
    })

    it('calls onStop with the entry id and leaves the answer on screen', async () => {
      const { onStop } = setupStop({ state: 'playing' })
      await userEvent.click(screen.getByRole('button', { name: 'Stop audio' }))
      expect(onStop).toHaveBeenCalledExactlyOnceWith(5)
      expect(screen.getAllByText(fixtures.bar.answer).length).toBeGreaterThan(0)
    })
  })

  it('no Replay without an onReplay handler, and none on pending or failed entries', () => {
    setup(entryFor('bar'))
    expect(screen.queryByRole('button', { name: 'Replay' })).not.toBeInTheDocument()
    setupVoice(failedEntry('Connection lost.', 8), { state: 'idle' })
    expect(screen.queryByRole('button', { name: 'Replay' })).not.toBeInTheDocument()
  })
})

describe('EntryCard timings line', () => {
  const timed = (overrides: Partial<Entry> = {}) =>
    entryFor('bar', { startedAt: 1000, heardMs: 900, totalMs: 2400, ...overrides })
  const FULL = 'Heard in 0.9 s · Answered in 2.4 s · Audio after 4.1 s'
  const setupVoice = (entry: Entry, audio: EntryAudio) =>
    render(<EntryCard entry={entry} onToggle={vi.fn()} onRetry={vi.fn()} audio={audio} onReplay={vi.fn()} />)

  it('voice path: Heard, Answered and Audio after (first playing minus startedAt)', () => {
    setupVoice(timed({ source: 'voice' }), { state: 'playing', playingAt: 5100 })
    expect(screen.getByText(FULL)).toHaveClass('muted')
  })

  it('text path: no Heard', () => {
    setupVoice(timed({ heardMs: undefined }), { state: 'playing', playingAt: 5100 })
    expect(screen.getByText('Answered in 2.4 s · Audio after 4.1 s')).toBeInTheDocument()
  })

  it('no audio yet: no Audio after', () => {
    setupVoice(timed(), { state: 'loading' })
    expect(screen.getByText('Heard in 0.9 s · Answered in 2.4 s')).toBeInTheDocument()
  })

  it('a result without timings (contract A) leaves out Answered and keeps the rest', () => {
    setupVoice(timed({ totalMs: undefined }), { state: 'playing', playingAt: 5100 })
    expect(screen.getByText('Heard in 0.9 s · Audio after 4.1 s')).toBeInTheDocument()
  })

  it('no numbers at all: no line', () => {
    setup(entryFor('bar'))
    expect(screen.queryByText(/ in \d|Audio after/)).not.toBeInTheDocument()
  })

  it('a replay (audio loading again, same first playingAt) leaves the line unchanged', () => {
    const { rerender } = render(
      <EntryCard entry={timed()} onToggle={vi.fn()} onRetry={vi.fn()} audio={{ state: 'idle', playingAt: 5100 }} onReplay={vi.fn()} />,
    )
    expect(screen.getByText(FULL)).toBeInTheDocument()
    rerender(
      <EntryCard entry={timed()} onToggle={vi.fn()} onRetry={vi.fn()} audio={{ state: 'loading', playingAt: 5100 }} onReplay={vi.fn()} />,
    )
    expect(screen.getByText(FULL)).toBeInTheDocument()
  })

  it('failed and pending entries have no line', () => {
    setup(failedEntry('Connection lost.', 8))
    expect(screen.queryByText(/ in \d/)).not.toBeInTheDocument()
  })
})

describe('EntryCard accessibility', () => {
  it('has no axe violations with the voice controls and "Voice unavailable"', async () => {
    const { container } = render(
      <EntryCard entry={entryFor('bar')} onToggle={vi.fn()} onRetry={vi.fn()} audio={{ state: 'unavailable' }} onReplay={vi.fn()} />,
    )
    expect(await axe(container)).toHaveNoViolations()
  })

  it.each([
    ['answered', entryFor('bar')],
    ['refusal', entryFor('no-answer')],
    ['failed', failedEntry('Connection lost.', 5)],
  ])('has no axe violations: %s', async (_label, entry) => {
    const { container } = setup(entry)
    expect(await axe(container)).toHaveNoViolations()
  })
})
