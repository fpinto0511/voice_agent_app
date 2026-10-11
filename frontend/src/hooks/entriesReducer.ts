import type { AskResponse } from '../api/types'

export const MAX_ENTRIES = 20

export interface Entry {
  id: number
  question: string
  source: 'text' | 'voice'
  status: 'pending' | 'answered' | 'failed'
  result?: AskResponse
  errorMessage?: string
  statusLabel?: string // what the pending entry is doing now (FR-FE-10)
  totalMs?: number // server time for the timings line (FR-FE-27)
  open: boolean
}

export type EntriesAction =
  | { type: 'start'; id: number; question: string; source: Entry['source'] }
  | { type: 'status'; id: number; label: string }
  | { type: 'answered'; id: number; result: AskResponse; totalMs?: number }
  | { type: 'failed'; id: number; errorMessage: string }
  | { type: 'toggle'; id: number }
  | { type: 'retry'; id: number }

const update = (state: Entry[], id: number, change: (entry: Entry) => Entry) =>
  state.map((entry) => (entry.id === id ? change(entry) : entry))

export function entriesReducer(state: Entry[], action: EntriesAction): Entry[] {
  switch (action.type) {
    case 'start': {
      const entry: Entry = { id: action.id, question: action.question, source: action.source, status: 'pending', open: true }
      // The new entry opens and the others collapse (FR-FE-30); the oldest falls off past the cap (FR-FE-32).
      return [...state.map((e) => ({ ...e, open: false })), entry].slice(-MAX_ENTRIES)
    }
    case 'status':
      return update(state, action.id, (e) => ({ ...e, statusLabel: action.label }))
    case 'answered':
      return update(state, action.id, (e) => ({
        ...e,
        status: 'answered',
        result: action.result,
        totalMs: action.totalMs,
        statusLabel: undefined,
      }))
    case 'failed':
      return update(state, action.id, (e) => ({
        ...e,
        status: 'failed',
        errorMessage: action.errorMessage,
        statusLabel: undefined,
      }))
    case 'toggle':
      return update(state, action.id, (e) => ({ ...e, open: !e.open }))
    case 'retry':
      // Same entry, same question: it goes back to pending instead of adding a new one.
      return update(state, action.id, (e) => ({ ...e, status: 'pending', errorMessage: undefined, statusLabel: undefined }))
  }
}
