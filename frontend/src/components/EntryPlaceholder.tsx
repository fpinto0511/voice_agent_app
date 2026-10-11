import type { Entry } from '../hooks/entriesReducer'

// Shows only the question. The entry-card issue replaces this component.
export function EntryPlaceholder({ entry }: { entry: Entry }) {
  return <p>{entry.question}</p>
}
