import { describe, expect, it } from 'vitest'
import { fixtures } from '../fixtures'
import { formatTimings } from '../timings'
import { entriesReducer, type Entry } from './entriesReducer'

const start = (id: number, question = `q${id}`) => ({ type: 'start' as const, id, question, source: 'text' as const })
const startMany = (n: number): Entry[] =>
  Array.from({ length: n }, (_, i) => i + 1).reduce<Entry[]>((state, id) => entriesReducer(state, start(id)), [])

describe('entriesReducer', () => {
  it('start on an empty list gives one open pending entry', () => {
    const state = entriesReducer([], start(1, 'Who scored most?'))
    expect(state).toEqual([
      { id: 1, question: 'Who scored most?', source: 'text', status: 'pending', open: true },
    ])
  })

  it('a second start gives two entries with only the new one open', () => {
    const state = startMany(2)
    expect(state.map((e) => e.open)).toEqual([false, true])
  })

  it('toggle opens a collapsed entry without changing the others', () => {
    const state = entriesReducer(startMany(3), { type: 'toggle', id: 1 })
    expect(state.map((e) => e.open)).toEqual([true, false, true])
  })

  it('toggling the open entry collapses it', () => {
    const state = entriesReducer(startMany(2), { type: 'toggle', id: 2 })
    expect(state.map((e) => e.open)).toEqual([false, false])
  })

  it('with 20 entries, start drops the oldest and appends the new one', () => {
    const state = entriesReducer(startMany(20), start(21))
    expect(state).toHaveLength(20)
    expect(state[0].id).toBe(2)
    expect(state.at(-1)?.id).toBe(21)
  })

  it('with 19 entries, start keeps all 20', () => {
    const state = entriesReducer(startMany(19), start(20))
    expect(state).toHaveLength(20)
    expect(state[0].id).toBe(1)
  })

  it('answered stores the result and sets the status', () => {
    const state = entriesReducer(startMany(1), { type: 'answered', id: 1, result: fixtures.bar })
    expect(state[0]).toMatchObject({ status: 'answered', result: fixtures.bar })
  })

  it('failed sets the status and the message', () => {
    const state = entriesReducer(startMany(1), { type: 'failed', id: 1, errorMessage: 'Connection lost.' })
    expect(state[0]).toMatchObject({ status: 'failed', errorMessage: 'Connection lost.' })
  })

  it('retry returns the same id to pending with no message', () => {
    const failed = entriesReducer(startMany(1), { type: 'failed', id: 1, errorMessage: 'Connection lost.' })
    const state = entriesReducer(failed, { type: 'retry', id: 1 })
    expect(state).toHaveLength(1)
    expect(state[0]).toMatchObject({ id: 1, status: 'pending' })
    expect(state[0].errorMessage).toBeUndefined()
  })

  it('status sets the label shown while the entry is pending', () => {
    const state = entriesReducer(startMany(1), { type: 'status', id: 1, label: 'Running a query...' })
    expect(state[0]).toMatchObject({ status: 'pending', statusLabel: 'Running a query...' })
  })

  it('answered stores the total time and clears the label', () => {
    const labelled = entriesReducer(startMany(1), { type: 'status', id: 1, label: 'Thinking...' })
    const state = entriesReducer(labelled, { type: 'answered', id: 1, result: fixtures.bar, totalMs: 1200 })
    expect(state[0].totalMs).toBe(1200)
    expect(state[0].statusLabel).toBeUndefined()
  })

  it('failed and retry clear the label', () => {
    const labelled = entriesReducer(startMany(1), { type: 'status', id: 1, label: 'Thinking...' })
    const failed = entriesReducer(labelled, { type: 'failed', id: 1, errorMessage: 'x' })
    expect(failed[0].statusLabel).toBeUndefined()
    const retried = entriesReducer(entriesReducer(failed, { type: 'status', id: 1, label: 'Thinking...' }), { type: 'retry', id: 1 })
    expect(retried[0].statusLabel).toBeUndefined()
  })

  it('start keeps when the question began and how long hearing it took; retry restarts the clock and drops the old hearing time', () => {
    const started = entriesReducer([], { ...start(1), source: 'voice', startedAt: 100, heardMs: 900 })
    expect(started[0]).toMatchObject({ startedAt: 100, heardMs: 900 })
    const failed = entriesReducer(started, { type: 'failed', id: 1, errorMessage: 'x' })
    const retried = entriesReducer(failed, { type: 'retry', id: 1, startedAt: 5000 })
    expect(retried[0].startedAt).toBe(5000)
    expect(retried[0].heardMs).toBeUndefined()
  })

  it('the timings line of a retried voice entry has no Heard part (the retry did not transcribe)', () => {
    const started = entriesReducer([], { ...start(1), source: 'voice', startedAt: 100, heardMs: 900 })
    const failed = entriesReducer(started, { type: 'failed', id: 1, errorMessage: 'x' })
    const retried = entriesReducer(failed, { type: 'retry', id: 1, startedAt: 5000 })
    const answered = entriesReducer(retried, { type: 'answered', id: 1, result: fixtures.bar, totalMs: 1200 })
    expect(formatTimings({ heardMs: answered[0].heardMs, answeredMs: answered[0].totalMs })).toBe('Answered in 1.2 s')
  })

  it('actions for an id that is no longer in the list change nothing', () => {
    const state = startMany(2)
    expect(entriesReducer(state, { type: 'failed', id: 99, errorMessage: 'x' })).toEqual(state)
  })
})
